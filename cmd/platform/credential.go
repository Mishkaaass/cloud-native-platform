package main

import (
	"errors"
	"fmt"
	"io"
	"net/http"
	"os"
)

// The target is fixed to the owned inventory service. Secret bytes arrive on
// stdin from the local operator, never on the command line or in logs.
func credentialCheck(expected int) error {
	if expected != http.StatusOK && expected != http.StatusUnauthorized {
		return errors.New("credential check requires expected HTTP 200 or 401")
	}
	secret, err := io.ReadAll(io.LimitReader(os.Stdin, 257))
	if err != nil || len(secret) < 32 || len(secret) > 256 {
		return errors.New("invalid credential challenge input")
	}
	defer clear(secret)
	req, err := http.NewRequest(http.MethodGet, "http://inventory:8080/internal/catalog", nil)
	if err != nil {
		return errors.New("credential challenge request failed")
	}
	req.Header.Set("X-Inventory-Token", string(secret))
	resp, err := client().Do(req)
	if err != nil {
		return errors.New("credential challenge transport failed")
	}
	defer resp.Body.Close()
	_, _ = io.Copy(io.Discard, io.LimitReader(resp.Body, 4096))
	if resp.StatusCode != expected {
		return fmt.Errorf("credential challenge returned HTTP %d; expected %d", resp.StatusCode, expected)
	}
	return nil
}
