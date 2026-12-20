package apicmd

import (
	"strings"
	"testing"

	"github.com/Cloverhound/webex-cli/sdk/webexops"
)

func TestOnlyTestedFactsStopAWrite(t *testing.T) {
	op := &webexops.Operation{ID: "Thing", Method: "POST", BodyFacts: &webexops.BodyFacts{
		Required: []string{"name"},
		Fields: []webexops.FieldFacts{{Path: "type", WriteEnum: []string{"A", "B"},
			Evidence: map[webexops.Rule]string{webexops.RuleWriteEnum: "codegen/overlays/probes/x.sh"}}},
	}}
	if err := refuseUntrue(op, []byte(`{"type":"A"}`)); err != nil {
		t.Fatalf("a field only the spec requires stopped the write: %v", err)
	}
	err := refuseUntrue(op, []byte(`{"type":"C"}`))
	if err == nil || !strings.Contains(err.Error(), `type is "C"; a write takes only A or B. (tested: codegen/overlays/probes/x.sh)`) ||
		!strings.Contains(err.Error(), "--skip-checks") || strings.Contains(err.Error(), "name is required") {
		t.Fatalf("error %v", err)
	}
	if err := refuseUntrue(op, []byte(`not json`)); err != nil {
		t.Fatalf("a body that is not JSON was refused: %v", err)
	}
	if !hasTestedFacts(op.BodyFacts) || hasTestedFacts(&webexops.BodyFacts{Required: []string{"name"}}) || hasTestedFacts(nil) {
		t.Fatal("hasTestedFacts")
	}
}
