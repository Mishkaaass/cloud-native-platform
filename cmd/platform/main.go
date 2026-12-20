package main

import (
	"context"
	"crypto/sha256"
	"crypto/subtle"
	"embed"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"log"
	"net"
	"net/http"
	"net/url"
	"os"
	"os/signal"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"syscall"
	"time"
)

// release is assigned at image build time. v2 adds a real pricing change;
// broken is an intentionally unready release used only in the rollback lab.
var release = "dev"

//go:embed index.html
var assets embed.FS

type product struct {
	SKU   string `json:"sku"`
	Name  string `json:"name"`
	Price int    `json:"price_cents"`
	Stock int    `json:"stock"`
}

var catalog = []product{{"desk-lamp", "Studio lamp", 3900, 24}, {"headphones", "Wireless headphones", 7900, 15}, {"backpack", "Travel backpack", 5900, 12}}

type quoteRequest struct {
	SKU      string `json:"sku"`
	Quantity int    `json:"quantity"`
}
type quoteResponse struct {
	SKU      string `json:"sku"`
	Quantity int    `json:"quantity"`
	Subtotal int    `json:"subtotal_cents"`
	Shipping int    `json:"shipping_cents"`
	Total    int    `json:"total_cents"`
	Release  string `json:"release"`
	Pod      string `json:"pod"`
}
type app struct {
	role, token, inventory, pod string
	client                      *http.Client
	requests                    atomic.Uint64
}

func env(key, fallback string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return fallback
}
func writeJSON(w http.ResponseWriter, status int, data any) {
	w.Header().Set("Content-Type", "application/json")
	w.Header().Set("Cache-Control", "no-store")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(data)
}
func fail(w http.ResponseWriter, status int, message string) {
	writeJSON(w, status, map[string]string{"error": message})
}
func (a *app) authorized(r *http.Request) bool {
	return a.token != "" && subtle.ConstantTimeCompare([]byte(r.Header.Get("X-Inventory-Token")), []byte(a.token)) == 1
}
func (a *app) fetchCatalog(ctx context.Context) ([]product, error) {
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, a.inventory+"/internal/catalog", nil)
	if err != nil {
		return nil, err
	}
	req.Header.Set("X-Inventory-Token", a.token)
	resp, err := a.client.Do(req)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		return nil, fmt.Errorf("inventory status %d", resp.StatusCode)
	}
	var products []product
	err = json.NewDecoder(io.LimitReader(resp.Body, 64<<10)).Decode(&products)
	return products, err
}
func (a *app) routes() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /healthz", func(w http.ResponseWriter, r *http.Request) { writeJSON(w, 200, map[string]string{"status": "alive"}) })
	mux.HandleFunc("GET /readyz", func(w http.ResponseWriter, r *http.Request) {
		if release == "broken" && a.role == "gateway" {
			fail(w, 503, "intentional readiness failure")
			return
		}
		writeJSON(w, 200, map[string]string{"status": "ready"})
	})
	if a.role == "inventory" {
		mux.HandleFunc("GET /internal/catalog", func(w http.ResponseWriter, r *http.Request) {
			if !a.authorized(r) {
				fail(w, 401, "unauthorized")
				return
			}
			writeJSON(w, 200, catalog)
		})
	} else {
		mux.HandleFunc("GET /{$}", func(w http.ResponseWriter, r *http.Request) {
			b, _ := assets.ReadFile("index.html")
			w.Header().Set("Content-Type", "text/html; charset=utf-8")
			w.Header().Set("Cache-Control", "no-store")
			_, _ = w.Write(b)
		})
		mux.HandleFunc("GET /api/status", func(w http.ResponseWriter, r *http.Request) {
			writeJSON(w, 200, map[string]any{"release": release, "pod": a.pod, "requests": a.requests.Load()})
		})
		mux.HandleFunc("GET /api/catalog", func(w http.ResponseWriter, r *http.Request) {
			p, err := a.fetchCatalog(r.Context())
			if err != nil {
				fail(w, 503, "inventory unavailable")
				return
			}
			writeJSON(w, 200, p)
		})
		mux.HandleFunc("POST /api/quote", func(w http.ResponseWriter, r *http.Request) {
			r.Body = http.MaxBytesReader(w, r.Body, 4096)
			defer r.Body.Close()
			dec := json.NewDecoder(r.Body)
			dec.DisallowUnknownFields()
			var input quoteRequest
			if err := dec.Decode(&input); err != nil {
				fail(w, 400, "invalid request")
				return
			}
			var extra any
			if dec.Decode(&extra) != io.EOF {
				fail(w, 400, "one JSON object required")
				return
			}
			if input.Quantity < 1 || input.Quantity > 10 || len(input.SKU) > 64 {
				fail(w, 400, "quantity must be 1-10 and SKU valid")
				return
			}
			items, err := a.fetchCatalog(r.Context())
			if err != nil {
				fail(w, 503, "inventory unavailable")
				return
			}
			for _, p := range items {
				if p.SKU == input.SKU {
					if p.Stock < input.Quantity {
						fail(w, 409, "insufficient stock")
						return
					}
					subtotal := p.Price * input.Quantity
					shipping := 700
					if release == "v2" && subtotal >= 10000 {
						shipping = 0
					}
					writeJSON(w, 200, quoteResponse{p.SKU, input.Quantity, subtotal, shipping, subtotal + shipping, release, a.pod})
					return
				}
			}
			fail(w, 404, "unknown product")
		})
		// Fixed bounded CPU work, no arbitrary user-supplied computation. Local lab only.
		mux.HandleFunc("GET /api/work", func(w http.ResponseWriter, r *http.Request) {
			var h [32]byte
			for i := 0; i < 220000; i++ {
				if i%4096 == 0 && r.Context().Err() != nil {
					return
				}
				h = sha256.Sum256(h[:])
			}
			writeJSON(w, 200, map[string]string{"release": release, "pod": a.pod, "checksum": hex.EncodeToString(h[:8])})
		})
	}
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("X-Content-Type-Options", "nosniff")
		w.Header().Set("X-Frame-Options", "DENY")
		w.Header().Set("Referrer-Policy", "no-referrer")
		w.Header().Set("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'")
		a.requests.Add(1)
		mux.ServeHTTP(w, r)
	})
}
func runServer(role string) error {
	if role != "gateway" && role != "inventory" {
		return errors.New("unknown role")
	}
	token := os.Getenv("INVENTORY_TOKEN")
	if len(token) < 32 {
		return errors.New("INVENTORY_TOKEN must be at least 32 bytes")
	}
	target := env("INVENTORY_URL", "http://inventory:8080")
	u, err := url.Parse(target)
	if err != nil || u.Scheme != "http" || u.Host == "" || u.User != nil {
		return errors.New("invalid inventory URL")
	}
	a := &app{role: role, token: token, inventory: strings.TrimRight(target, "/"), pod: env("POD_NAME", "local"), client: &http.Client{Timeout: 2 * time.Second, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}}
	srv := &http.Server{Addr: env("LISTEN_ADDR", ":8080"), Handler: a.routes(), ReadHeaderTimeout: 3 * time.Second, ReadTimeout: 5 * time.Second, WriteTimeout: 8 * time.Second, IdleTimeout: 20 * time.Second, MaxHeaderBytes: 16 << 10}
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	go func() {
		<-ctx.Done()
		shutdown, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()
		_ = srv.Shutdown(shutdown)
	}()
	log.Printf("role=%s release=%s pod=%s", role, release, a.pod)
	err = srv.ListenAndServe()
	if errors.Is(err, http.ErrServerClosed) {
		return nil
	}
	return err
}
func client() *http.Client {
	return &http.Client{Timeout: 4 * time.Second, Transport: &http.Transport{Proxy: nil, DisableKeepAlives: true, DialContext: (&net.Dialer{Timeout: 2 * time.Second}).DialContext}, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
}
func internalURL(s string) bool {
	u, e := url.Parse(s)
	if e != nil || u.Scheme != "http" || u.User != nil || u.Fragment != "" || u.Port() != "8080" {
		return false
	}
	h := u.Hostname()
	return h == "gateway" || h == "inventory" || h == "gateway-stable" || h == "gateway-canary" || strings.HasSuffix(h, ".cloud-native.svc.cluster.local")
}
func request(c *http.Client, target string) (int, []byte, error) {
	resp, e := c.Get(target)
	if e != nil {
		return 0, nil, e
	}
	defer resp.Body.Close()
	b, e := io.ReadAll(io.LimitReader(resp.Body, 64<<10))
	return resp.StatusCode, b, e
}
// waitForOK is a bounded positive readiness check, not an acceptance retry.
// Three successive real HTTP 200 responses are required before sampling.
func waitForOK(c *http.Client, target string, timeout, interval time.Duration) error {
	ctx, cancel := context.WithTimeout(context.Background(), timeout)
	defer cancel()
	streak := 0
	var last error
	for ctx.Err() == nil {
		req, err := http.NewRequestWithContext(ctx, http.MethodGet, target, nil)
		if err != nil {
			return err
		}
		resp, err := c.Do(req)
		if err == nil {
			_, err = io.Copy(io.Discard, io.LimitReader(resp.Body, 64<<10))
			resp.Body.Close()
			if err == nil && resp.StatusCode != http.StatusOK {
				err = fmt.Errorf("HTTP %d", resp.StatusCode)
			}
		}
		if err == nil {
			streak++
			if streak == 3 {
				return nil
			}
		} else {
			last = err
			streak = 0
		}
		select {
		case <-ctx.Done():
		case <-time.After(interval):
		}
	}
	return fmt.Errorf("HTTP readiness did not converge (last error: %v; consecutive successes: %d): %w", last, streak, ctx.Err())
}

func awaitHTTP(target string) error {
	if !internalURL(target) {
		return errors.New("invalid readiness target")
	}
	return waitForOK(client(), target, 60*time.Second, time.Second)
}

// Both allowed and forbidden connections originate from the same restricted Pod.
// A denied connection is never retried or treated as a successful HTTP request.
func networkCheck() error {
	const allowed = "http://gateway:8080/api/catalog"
	if err := awaitHTTP(allowed); err != nil {
		return fmt.Errorf("allowed catalog before denial: %w", err)
	}
	if err := probe("http://inventory:8080/internal/catalog", "timeout"); err != nil {
		return err
	}
	if err := probe(allowed, "200"); err != nil {
		return fmt.Errorf("allowed catalog after denial: %w", err)
	}
	fmt.Println("PASS: allowed catalog and denied inventory verified from the same Pod")
	return nil
}

func sample(target string, count int) error {
	if !internalURL(target) || count < 1 || count > 200 {
		return errors.New("invalid sample target/count")
	}
	c := client()
	if err := waitForOK(c, target, 60*time.Second, time.Second); err != nil {
		return err
	}
	counts := map[string]int{}
	pods := map[string]int{}
	for i := 0; i < count; i++ {
		code, b, e := request(c, target)
		if e != nil || code != 200 {
			return fmt.Errorf("request %d failed (status=%d)", i, code)
		}
		var s struct{ Release, Pod string }
		if json.Unmarshal(b, &s) != nil || s.Release == "" || s.Pod == "" {
			return errors.New("invalid status response")
		}
		counts[s.Release]++
		pods[s.Pod]++
	}
	return json.NewEncoder(os.Stdout).Encode(map[string]any{"requests": count, "releases": counts, "pods": pods})
}
func probe(target, expected string) error {
	if !internalURL(target) {
		return errors.New("invalid probe target")
	}
	if expected == "timeout" {
		u, _ := url.Parse(target)
		ctx, cancel := context.WithTimeout(context.Background(), 3*time.Second)
		defer cancel()
		addresses, err := net.DefaultResolver.LookupHost(ctx, u.Hostname())
		if err != nil || len(addresses) == 0 {
			return errors.New("DNS must resolve before testing isolation")
		}
		// Prove a TCP timeout to a resolved Service address, not merely HTTP 401 or a DNS failure.
		for _, address := range addresses {
			conn, err := net.DialTimeout("tcp", net.JoinHostPort(address, u.Port()), 2*time.Second)
			if conn != nil {
				conn.Close()
			}
			var ne net.Error
			if err == nil || !errors.As(err, &ne) || !ne.Timeout() {
				return fmt.Errorf("expected TCP timeout; received %v", err)
			}
		}
		fmt.Println("PASS: DNS resolved and direct TCP connection timed out")
		return nil
	}
	code, _, err := request(client(), target)
	if err != nil {
		return err
	}
	if strconv.Itoa(code) != expected {
		return fmt.Errorf("expected %s got %d", expected, code)
	}
	fmt.Printf("PASS: HTTP %d\n", code)
	return nil
}

func load(target string, seconds, workers int) error {
	if !internalURL(target) || seconds < 1 || seconds > 300 || workers < 1 || workers > 12 {
		return errors.New("invalid bounded load")
	}
	ctx, cancel := context.WithTimeout(context.Background(), time.Duration(seconds)*time.Second)
	defer cancel()
	var ok, bad atomic.Uint64
	var wg sync.WaitGroup
	c := client()
	for i := 0; i < workers; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for ctx.Err() == nil {
				req, e := http.NewRequestWithContext(ctx, http.MethodGet, target, nil)
				if e != nil {
					return
				}
				resp, e := c.Do(req)
				if e == nil {
					_, _ = io.Copy(io.Discard, io.LimitReader(resp.Body, 4096))
					resp.Body.Close()
					if resp.StatusCode == 200 {
						ok.Add(1)
						continue
					}
				}
				if ctx.Err() == nil {
					bad.Add(1)
					time.Sleep(40 * time.Millisecond)
				}
			}
		}()
	}
	wg.Wait()
	fmt.Printf("completed=%d failed=%d\n", ok.Load(), bad.Load())
	if ok.Load() == 0 {
		return errors.New("no successful work requests")
	}
	return nil
}
func number(s string) int { n, _ := strconv.Atoi(s); return n }
func main() {
	args := os.Args[1:]
	if len(args) == 0 {
		args = []string{"gateway"}
	}
	var err error
	switch args[0] {
	case "gateway", "inventory":
		err = runServer(args[0])
	case "sample":
		if len(args) != 3 {
			err = errors.New("sample URL COUNT")
		} else {
			err = sample(args[1], number(args[2]))
		}
	case "await-http":
		if len(args) != 2 {
			err = errors.New("await-http URL")
		} else if err = awaitHTTP(args[1]); err == nil {
			fmt.Println("PASS: three consecutive HTTP 200 readiness responses")
		}
	case "network-check":
		if len(args) != 1 {
			err = errors.New("network-check takes no arguments")
		} else {
			err = networkCheck()
		}
	case "probe":
		if len(args) != 3 {
			err = errors.New("probe URL STATUS|timeout")
		} else {
			err = probe(args[1], args[2])
		}
	case "load":
		if len(args) != 4 {
			err = errors.New("load URL SECONDS WORKERS")
		} else {
			err = load(args[1], number(args[2]), number(args[3]))
		}
	default:
		err = errors.New("unknown command")
	}
	if err != nil {
		log.Fatal(err)
	}
}
