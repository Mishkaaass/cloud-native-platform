package main

import (
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

const token = "synthetic-test-only-token-123456789"

func apps(t *testing.T) (*app, *httptest.Server) {
	t.Helper()
	inv := httptest.NewServer((&app{role: "inventory", token: token}).routes())
	t.Cleanup(inv.Close)
	return &app{role: "gateway", token: token, inventory: inv.URL, pod: "test-pod", client: &http.Client{Timeout: time.Second}}, inv
}
func req(h http.Handler, method, path, body string) *httptest.ResponseRecorder {
	w := httptest.NewRecorder()
	h.ServeHTTP(w, httptest.NewRequest(method, path, strings.NewReader(body)))
	return w
}
func TestInventoryAuth(t *testing.T) {
	a := &app{role: "inventory", token: token}
	if w := req(a.routes(), "GET", "/internal/catalog", ""); w.Code != 401 {
		t.Fatal(w.Code)
	}
	r := httptest.NewRequest("GET", "/internal/catalog", nil)
	r.Header.Set("X-Inventory-Token", token)
	w := httptest.NewRecorder()
	a.routes().ServeHTTP(w, r)
	if w.Code != 200 || !strings.Contains(w.Body.String(), "headphones") {
		t.Fatal(w.Code, w.Body.String())
	}
}
func TestQuote(t *testing.T) {
	a, _ := apps(t)
	prev := release
	defer func() { release = prev }()
	for _, v := range []string{"v1", "v2"} {
		release = v
		w := req(a.routes(), "POST", "/api/quote", `{"sku":"headphones","quantity":2}`)
		var q quoteResponse
		if w.Code != 200 || json.Unmarshal(w.Body.Bytes(), &q) != nil || q.Release != v || q.Pod != "test-pod" || q.Subtotal != 15800 {
			t.Fatal(w.Code, w.Body.String())
		}
		want := 700
		if v == "v2" {
			want = 0
		}
		if q.Shipping != want || q.Total != 15800+want {
			t.Fatal(q)
		}
	}
}
func TestInvalidRequests(t *testing.T) {
	a, _ := apps(t)
	for _, c := range []struct {
		body   string
		status int
	}{{`{"sku":"headphones","quantity":0}`, 400}, {`{"sku":"headphones","quantity":11}`, 400}, {`{"sku":"unknown","quantity":1}`, 404}, {`{"sku":"headphones","quantity":1,"extra":true}`, 400}, {`{"sku":"headphones","quantity":1}{}`, 400}, {strings.Repeat("x", 5000), 400}} {
		if w := req(a.routes(), "POST", "/api/quote", c.body); w.Code != c.status {
			t.Fatalf("%d != %d: %s", w.Code, c.status, w.Body)
		}
	}
}
func TestDependencyFailure(t *testing.T) {
	a, inv := apps(t)
	inv.Close()
	if w := req(a.routes(), "GET", "/api/catalog", ""); w.Code != 503 {
		t.Fatal(w.Code)
	}
	if w := req(a.routes(), "GET", "/healthz", ""); w.Code != 200 {
		t.Fatal(w.Code)
	}
}
func TestBadRelease(t *testing.T) {
	a, _ := apps(t)
	prev := release
	defer func() { release = prev }()
	release = "broken"
	if w := req(a.routes(), "GET", "/readyz", ""); w.Code != 503 {
		t.Fatal(w.Code)
	}
	if w := req(a.routes(), "GET", "/healthz", ""); w.Code != 200 {
		t.Fatal(w.Code)
	}
}
func TestStatusAndUI(t *testing.T) {
	a, _ := apps(t)
	w := req(a.routes(), "GET", "/api/status", "")
	if w.Code != 200 || !strings.Contains(w.Body.String(), "test-pod") {
		t.Fatal(w.Body)
	}
	w = req(a.routes(), "GET", "/", "")
	if w.Code != 200 || !strings.Contains(w.Body.String(), "Get live quote") || w.Header().Get("X-Frame-Options") != "DENY" {
		t.Fatal(w.Code)
	}
	if w = req(a.routes(), "GET", "/internal/catalog", ""); w.Code != 404 {
		t.Fatal(w.Code)
	}
}
func TestCatalogTokenMismatch(t *testing.T) {
	a, _ := apps(t)
	a.token = "wrong"
	if _, e := a.fetchCatalog(context.Background()); e == nil {
		t.Fatal("expected authorization failure")
	}
}
func TestLoadBounds(t *testing.T) {
	for _, s := range []string{"http://example.org:8080", "https://gateway:8080", "http://gateway:80", "http://user@gateway:8080"} {
		if internalURL(s) {
			t.Fatal(s)
		}
	}
	if load("http://gateway:8080/api/work", 301, 1) == nil {
		t.Fatal("unbounded duration")
	}
}

func TestPositiveReadinessRequiresConsecutiveSuccess(t *testing.T) {
	var calls atomic.Int32
	s := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch calls.Add(1) {
		case 1, 4:
			w.WriteHeader(503)
		default:
			w.WriteHeader(200)
		}
	}))
	defer s.Close()
	if err := waitForOK(s.Client(), s.URL, 2*time.Second, time.Millisecond); err != nil {
		t.Fatal(err)
	}
	if calls.Load() != 7 {
		t.Fatalf("expected exactly seven calls, got %d", calls.Load())
	}
}

func TestPositiveReadinessFailsClosed(t *testing.T) {
	s := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(401)
	}))
	defer s.Close()
	if err := waitForOK(s.Client(), s.URL, 80*time.Millisecond, 5*time.Millisecond); err == nil {
		t.Fatal("persistent non-200 status must fail readiness")
	}
}
