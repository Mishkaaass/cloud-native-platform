package main

import (
	"context"
	"errors"
	"fmt"
	"net"
	"net/http"
	"syscall"
	"time"
)

// These checks are deliberately limited to the owned K3s lab's default IPv4 CIDRs.
// The operator also validates both addresses against the live Kubernetes API.
func labAddress(value string, secondOctet byte) bool {
	ip := net.ParseIP(value).To4()
	return ip != nil && ip[0] == 10 && ip[1] == secondOctet && ip.String() == value
}

func denialKind(err error) (string, error) {
	if err == nil {
		return "", errors.New("unexpected successful TCP connection")
	}
	if errors.Is(err, syscall.ECONNREFUSED) {
		return "refused", nil
	}
	var ne net.Error
	if errors.As(err, &ne) && ne.Timeout() {
		return "timeout", nil
	}
	return "", fmt.Errorf("unexpected transport failure: %w", err)
}

func inventoryTargets(serviceIP, podIP string) ([]string, error) {
	if !labAddress(serviceIP, 43) || !labAddress(podIP, 42) {
		return nil, errors.New("expected local K3s inventory Service and Pod IPv4 addresses")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 4*time.Second)
	defer cancel()
	ips, err := net.DefaultResolver.LookupHost(ctx, "inventory")
	if err != nil || len(ips) != 1 || ips[0] != serviceIP {
		return nil, fmt.Errorf("inventory DNS must resolve to the expected Service IP (got %v, error %v)", ips, err)
	}
	return []string{serviceIP, podIP}, nil
}

func verifyNetworkPath(mode, serviceIP, podIP string) error {
	c := client()
	const allowed = "http://gateway:8080/api/catalog"
	if mode == "network-check" {
		if err := awaitHTTP(allowed); err != nil {
			return fmt.Errorf("allowed catalog before denial: %w", err)
		}
	} else if mode != "network-control" {
		return errors.New("invalid network verification mode")
	}
	targets, err := inventoryTargets(serviceIP, podIP)
	if err != nil {
		return err
	}
	for _, ip := range targets {
		address := net.JoinHostPort(ip, "8080")
		if mode == "network-control" {
			// The real gateway Pod is network-authorized, but this request carries
			// no inventory credential. HTTP 401 proves the endpoint is listening
			// and its application-level authentication is still enabled.
			if err := waitForStatus(c, "http://"+address+"/internal/catalog", http.StatusUnauthorized, 30*time.Second, time.Second); err != nil {
				return fmt.Errorf("authorized network control for %s: %w", address, err)
			}
			fmt.Printf("PASS: gateway network path %s returned HTTP 401 without credentials\n", address)
			continue
		}
		// Each of two attempts must fail at TCP establishment. DNS failure,
		// HTTP 401, successful connect, and unexpected errors are never accepted.
		// Refusal or timeout is only meaningful with the paired live controls.
		for i := 0; i < 2; i++ {
			conn, dialErr := net.DialTimeout("tcp", address, 2*time.Second)
			if conn != nil {
				conn.Close()
				return fmt.Errorf("network isolation failed: established TCP to %s", address)
			}
			kind, err := denialKind(dialErr)
			if err != nil {
				return fmt.Errorf("network isolation %s: %w", address, err)
			}
			fmt.Printf("Observed denied TCP %s attempt %d: %s\n", address, i+1, kind)
		}
	}
	if mode == "network-check" {
		if err := probe(allowed, "200"); err != nil {
			return fmt.Errorf("allowed catalog after denial: %w", err)
		}
		fmt.Println("PASS: same probe retained catalog access; direct Service and Pod TCP failed")
	}
	return nil
}
