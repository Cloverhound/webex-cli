// Package sdk_test checks the rule that the SDK depends only on the standard
// library and itself, so another program can import it without the CLI.
package sdk_test

import (
	"os/exec"
	"strings"
	"testing"
)

// The CLI's packages, internal/ included, are in the same module, so an import
// of them would compile here; only this test stops it.
func TestTheSDKImportsOnlyTheStandardLibraryAndItself(t *testing.T) {
	out, err := exec.Command("go", "list", "-deps", "-f", "{{if not .Standard}}{{.ImportPath}}{{end}}", "./...").CombinedOutput()
	if err != nil {
		t.Fatalf("go list: %v\n%s", err, out)
	}
	const sdk = "github.com/Cloverhound/webex-cli/sdk"
	for _, path := range strings.Fields(string(out)) {
		if path != sdk && !strings.HasPrefix(path, sdk+"/") {
			t.Errorf("sdk depends on %s", path)
		}
	}
}
