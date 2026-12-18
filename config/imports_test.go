package config_test

import (
	"os/exec"
	"strings"
	"testing"
)

// The go.work at the repository root puts the CLI module in the same build,
// so an import of it would compile here; only this test stops it.
func TestConfigImportsOnlyTheSDKTheStandardLibraryAndItself(t *testing.T) {
	out, err := exec.Command("go", "list", "-deps", "-f", "{{if not .Standard}}{{.ImportPath}}{{end}}", "./...").CombinedOutput()
	if err != nil {
		t.Fatalf("go list: %v\n%s", err, out)
	}
	allowed := []string{"github.com/Cloverhound/webex-cli/config", "github.com/Cloverhound/webex-cli/sdk"}
	for _, path := range strings.Fields(string(out)) {
		ok := false
		for _, mod := range allowed {
			ok = ok || path == mod || strings.HasPrefix(path, mod+"/")
		}
		if !ok {
			t.Errorf("config depends on %s", path)
		}
	}
}
