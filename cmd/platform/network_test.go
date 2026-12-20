package main

import (
	"context"
	"errors"
	"fmt"
	"net"
	"syscall"
	"testing"
)

func TestDenialClassification(t *testing.T) {
	for _, c := range []struct {
		err error
		want string
	}{
		{fmt.Errorf("dial: %w", syscall.ECONNREFUSED), "refused"},
		{context.DeadlineExceeded, "timeout"},
		{nil, ""},
		{syscall.ENETUNREACH, ""},
		{errors.New("unknown failure"), ""},
		{&net.DNSError{Err: "no such host", Name: "inventory", IsNotFound: true}, ""},
	} {
		got, err := denialKind(c.err)
		if got != c.want || (err == nil) != (c.want != "") {
			t.Fatalf("denialKind(%v) = %q, %v", c.err, got, err)
		}
	}
}

func TestLabNetworkAddresses(t *testing.T) {
	if !labAddress("10.43.1.2", 43) || !labAddress("10.42.1.2", 42) {
		t.Fatal("expected local service and pod addresses")
	}
	for _, bad := range []string{"127.0.0.1", "169.254.169.254", "192.168.1.1", "inventory", "::ffff:10.42.1.2", "10.43.1.2"} {
		if labAddress(bad, 42) {
			t.Fatalf("unexpected address accepted: %s", bad)
		}
	}
}
