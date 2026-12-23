package webexops

import (
	"bytes"
	"encoding/json"
	"flag"
	"os"
	"testing"
)

var updateFacts = flag.Bool("update", false, "rewrite facts.json")

// facts.json is committed with the table it is written from, so a program in
// another language reads the facts of a tag.
func TestFactsFileMatchesTheTable(t *testing.T) {
	want, err := factsJSON()
	if err != nil {
		t.Fatal(err)
	}
	if *updateFacts {
		if err := os.WriteFile("facts.json", want, 0o644); err != nil {
			t.Fatal(err)
		}
		return
	}
	got, err := os.ReadFile("facts.json")
	if err != nil {
		t.Fatal(err)
	}
	if !bytes.Equal(got, want) {
		t.Fatal("facts.json differs from the operation table; run make codegen")
	}
}

func TestFactsFileNamesOperationsByGoName(t *testing.T) {
	data, err := factsJSON()
	if err != nil {
		t.Fatal(err)
	}
	var file struct {
		Version    int                        `json:"version"`
		Operations map[string]json.RawMessage `json:"operations"`
	}
	if err := json.Unmarshal(data, &file); err != nil {
		t.Fatal(err)
	}
	if file.Version != 1 || len(file.Operations) != len(exported) {
		t.Fatalf("version %d, %d operations, want 1 and %d", file.Version, len(file.Operations), len(exported))
	}
	var del struct {
		Method     string `json:"method"`
		NeedsFirst struct {
			Op string `json:"op"`
		} `json:"needsFirst"`
	}
	if err := json.Unmarshal(file.Operations["CallingDeleteLocationsByLocationId"], &del); err != nil {
		t.Fatal(err)
	}
	if del.Method != "DELETE" || del.NeedsFirst.Op != "CallingPostTelephonyConfigJobsLocationsDeleteCallingLocation" {
		t.Errorf("location delete: %+v", del)
	}
	if _, ok := file.Operations[del.NeedsFirst.Op]; !ok {
		t.Errorf("%s is not in the file", del.NeedsFirst.Op)
	}
}
