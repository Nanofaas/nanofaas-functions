package main

import (
	"bytes"
	"context"
	"encoding/base64"
	"encoding/json"
	"image/png"
	"os"
	"reflect"
	"testing"

	"github.com/Nanofaas/nanofaas-sdks/sdks/go/nanofaas"
)

func TestQRCodeContract(t *testing.T) {
	var fixture struct {
		Cases []struct {
			Name               string
			Input              map[string]any
			Expected           any
			ExpectedStatusCode int
		}
	}
	data, err := os.ReadFile("../tests/correctness.json")
	if err != nil {
		t.Fatal(err)
	}
	if err := json.Unmarshal(data, &fixture); err != nil {
		t.Fatal(err)
	}
	for _, tc := range fixture.Cases {
		t.Run(tc.Name, func(t *testing.T) {
			result, err := handleQRCode(context.Background(), nanofaas.InvocationRequest{Input: tc.Input})
			if err != nil {
				t.Fatal(err)
			}
			response, ok := result.(nanofaas.HandlerResponse)
			if !ok || response.StatusCode != tc.ExpectedStatusCode {
				t.Fatalf("got %#v, want status %d", result, tc.ExpectedStatusCode)
			}
			if response.StatusCode != 200 {
				if !reflect.DeepEqual(response.Output, tc.Expected) {
					t.Fatalf("got %#v, want %#v", response.Output, tc.Expected)
				}
				return
			}
			encoded, ok := response.Output.(string)
			if !ok || response.Headers["Content-Type"] != "image/png" || response.Encoding != "base64" {
				t.Fatalf("unexpected PNG envelope: %#v", response)
			}
			raw, err := base64.StdEncoding.DecodeString(encoded)
			if err != nil {
				t.Fatal(err)
			}
			img, err := png.Decode(bytes.NewReader(raw))
			if err != nil {
				t.Fatal(err)
			}
			size := 256
			if requested, ok := tc.Input["size"].(float64); ok {
				size = int(requested)
			}
			if img.Bounds().Dx() != size || img.Bounds().Dy() != size {
				t.Fatalf("got %v, want %dx%d", img.Bounds(), size, size)
			}
		})
	}
}
