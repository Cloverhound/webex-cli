package webexops

import (
	"strings"
	"testing"
)

const probe = "codegen/overlays/probes/x.sh"

var checked = &Operation{ID: "Thing", Method: "POST", BodyFacts: &BodyFacts{
	Required:         []string{"name", "overrides[]/type", "settings/level"},
	RequiredEvidence: map[string]string{"overrides[]/type": probe},
	RequiredWhen:     []RequiredWhen{{Field: "channelType", In: []string{"CHAT"}, Required: []string{"assetId"}, Evidence: probe}},
	Fields: []FieldFacts{
		{Path: "id", ReadOnly: true},
		{Path: "skills", NotNull: true, Evidence: map[Rule]string{RuleNotNull: probe}},
		{Path: "firstName", Clear: ClearNever, Evidence: map[Rule]string{RuleClearNever: probe}},
		{Path: "dialByName", Clear: ClearEither},
		{Path: "dialDigit", Clear: ClearNull, Evidence: map[Rule]string{RuleClearNull: probe}},
		{Path: "overrides[]/type", WriteEnum: []string{"WORKING_HOURS", "NON_WORKING_HOURS"}, Evidence: map[Rule]string{RuleWriteEnum: probe}},
		{Path: "number", Pattern: `^\S+$`, Evidence: map[Rule]string{RulePattern: probe}},
		{Path: "skillName", Immutable: true, Evidence: map[Rule]string{RuleImmutable: probe}},
	},
}}

func check(t *testing.T, op *Operation, body, prior string) []Problem {
	t.Helper()
	var before []byte
	if prior != "" {
		before = []byte(prior)
	}
	problems, err := op.Check([]byte(body), before)
	if err != nil {
		t.Fatal(err)
	}
	return problems
}

func find(problems []Problem, path string, rule Rule) *Problem {
	for i := range problems {
		if problems[i].Path == path && problems[i].Rule == rule {
			return &problems[i]
		}
	}
	return nil
}

func TestABodyThatKeepsEveryFactHasNoProblems(t *testing.T) {
	body := `{"name":"n","overrides":[{"type":"WORKING_HOURS"}],"settings":{"level":1},"channelType":"CHAT","assetId":"a",
		"skills":[],"firstName":"F","dialByName":"","dialDigit":null,"number":"123","skillName":"s"}`
	if problems := check(t, checked, body, `{"skillName":"s"}`); len(problems) != 0 {
		t.Fatalf("problems: %v", problems)
	}
}

func TestEachRuleIsReportedWithItsPathEvidenceAndAdvice(t *testing.T) {
	body := `{"id":"x","overrides":[{"type":"WORKING_HOURS"},{"type":"UNSELECTED"},{}],"settings":{},"channelType":"CHAT",
		"skills":null,"firstName":"","dialDigit":"","number":"1 2","skillName":"new"}`
	problems := check(t, checked, body, `{"skillName":"old"}`)
	cases := []struct {
		path     string
		rule     Rule
		tested   bool
		contains string
	}{
		{"name", RuleRequired, false, "name is required."},
		{"overrides[2]/type", RuleRequired, true, "Give WORKING_HOURS or NON_WORKING_HOURS."},
		{"settings/level", RuleRequired, false, "settings/level is required."},
		{"assetId", RuleRequiredWhen, true, "assetId is required when channelType is CHAT."},
		{"id", RuleReadOnly, false, "leave it out"},
		{"skills", RuleNotNull, true, "must not be null"},
		{"firstName", RuleClearNever, true, "can't be cleared"},
		{"dialDigit", RuleClearNull, true, `Webex refuses "" for it; send null to clear it.`},
		{"overrides[1]/type", RuleWriteEnum, true, `"UNSELECTED"; a write takes only WORKING_HOURS or NON_WORKING_HOURS.`},
		{"number", RulePattern, true, `"1 2"`},
		{"skillName", RuleImmutable, true, `it is "old"`},
	}
	for _, tc := range cases {
		p := find(problems, tc.path, tc.rule)
		switch {
		case p == nil:
			t.Errorf("no %s problem at %s in %v", tc.rule, tc.path, problems)
		case p.Tested() != tc.tested:
			t.Errorf("%s at %s: tested %v, want %v", tc.rule, tc.path, p.Tested(), tc.tested)
		case !strings.Contains(p.Message, tc.contains):
			t.Errorf("%s at %s: message %q lacks %q", tc.rule, tc.path, p.Message, tc.contains)
		}
	}
	if len(problems) != len(cases) {
		t.Errorf("%d problems, want %d: %v", len(problems), len(cases), problems)
	}
}

func TestAValueThatIsNotTextBreaksAWriteEnum(t *testing.T) {
	problems := check(t, checked, `{"name":"n","settings":{"level":1},"overrides":[{"type":false},{"type":null}]}`, "")
	if find(problems, "overrides[0]/type", RuleWriteEnum) == nil {
		t.Errorf("false passed the write enum: %v", problems)
	}
	if find(problems, "overrides[1]/type", RuleWriteEnum) != nil {
		t.Errorf("null was reported as a write enum problem: %v", problems)
	}
}

func TestAnEmptyOrNullBodyIsCheckedAsAnEmptyObject(t *testing.T) {
	op := &Operation{ID: "Thing", Method: "POST", BodyFacts: &BodyFacts{
		Required: []string{"settings"}, RequiredEvidence: map[string]string{"settings": probe}}}
	for _, body := range []string{"", "null", "  "} {
		problems, err := op.Check([]byte(body), nil)
		if err != nil || find(problems, "settings", RuleRequired) == nil {
			t.Errorf("body %q: %v, %v", body, problems, err)
		}
	}
}

func TestARequiredFieldSentAsNullIsPresent(t *testing.T) {
	op := &Operation{ID: "Thing", Method: "PUT", BodyFacts: &BodyFacts{Required: []string{"endpointId"}}}
	if problems := check(t, op, `{"endpointId":null}`, ""); len(problems) != 0 {
		t.Fatalf("a required field sent as null was reported: %v", problems)
	}
}

func TestAReadOnlyFieldSentAsNullIsReported(t *testing.T) {
	if find(check(t, checked, `{"id":null}`, ""), "id", RuleReadOnly) == nil {
		t.Fatal("a read-only field sent as null was not reported")
	}
}

func TestOnlyTestedRequirementsAreCheckedOnPartialWrites(t *testing.T) {
	for _, op := range []*Operation{
		{ID: "Patch", Method: "PATCH", BodyFacts: checked.BodyFacts},
		{ID: "Put", Method: "PUT", Put: PutKeepOmitted, BodyFacts: checked.BodyFacts},
	} {
		problems := check(t, op, `{"overrides":[{}]}`, "")
		if find(problems, "name", RuleRequired) != nil {
			t.Errorf("%s: a field only the spec requires was checked: %v", op.ID, problems)
		}
		if find(problems, "overrides[0]/type", RuleRequired) == nil {
			t.Errorf("%s: a tested requirement was not checked: %v", op.ID, problems)
		}
	}
}

func TestAnImmutableFieldIsLeftOutWithoutAPriorRead(t *testing.T) {
	if p := find(check(t, checked, `{"skillName":"new"}`, ""), "skillName", RuleImmutable); p != nil {
		t.Fatalf("problem without a prior read: %v", p)
	}
}

func TestABodyThatIsAListIsCheckedItemByItem(t *testing.T) {
	op := &Operation{ID: "List", Method: "PATCH", BodyFacts: &BodyFacts{
		Required: []string{"[]/op"}, RequiredEvidence: map[string]string{"[]/op": probe}}}
	if find(check(t, op, `[{"op":"add"},{"path":"/x"}]`, ""), "[1]/op", RuleRequired) == nil {
		t.Fatal("the second item's missing op was not reported")
	}
}

func TestCheckRefusesABodyThatIsNotJSON(t *testing.T) {
	if _, err := checked.Check([]byte("name=x"), nil); err == nil {
		t.Fatal("no error")
	}
	if problems, err := (&Operation{ID: "None"}).Check([]byte(`{}`), nil); err != nil || problems != nil {
		t.Fatalf("an operation without facts: %v, %v", problems, err)
	}
}

func TestGeneratedFactsCatchTheProbedMistakes(t *testing.T) {
	cases := []struct {
		op          *Operation
		body, prior string
		path        string
		rule        Rule
	}{
		{CcPostOrganizationByOrgidV2ContactServiceQueue, `{"name":"q","channelType":"TELEPHONY","queueRoutingType":"TEAM_BASED"}`, "",
			"defaultMusicInQueueMediaFileId", RuleRequiredWhen},
		{CcPostOrganizationByOrgidV2ContactServiceQueue, `{"name":"q","channelType":"TELEPHONY","queueRoutingType":"TEAM_BASED"}`, "",
			"callDistributionGroups", RuleRequiredWhen},
		{CcPutOrganizationByOrgidSkillById, `{"name":"new"}`, `{"name":"old"}`, "name", RuleImmutable},
		{CcPostOrganizationByOrgidAddressBookByAddressBookIdEntry, `{"name":"n","number":"+1 5550100"}`, "", "number", RulePattern},
		{CcPostOrganizationByOrgidOverrides, `{"name":"o","timezone":"UTC","overrides":[{"name":"x","workingHours":true,"type":"UNSELECTED"}]}`, "",
			"overrides[0]/type", RuleWriteEnum},
		{CcPostOrganizationByOrgidEntryPoint, `{"name":"e","channelType":"EMAIL","entryPointType":"INBOUND","active":true,"maximumActiveContacts":1,"serviceLevelThreshold":1}`, "",
			"assetId", RuleRequiredWhen},
		{CallingPutTelephonyConfigLocationsByLocationIdHuntGroupsByHuntGroupId, `{"lastName":""}`, "", "lastName", RuleClearNever},
		{CallingPutLocationsByLocationId, `{"address":{"country":"US"}}`, "", "name", RuleRequired},
		{DevicePutLocationsByLocationId, `{"name":"l","address":{"city":"x"}}`, "", "address/country", RuleRequired},
		{CallingPutTelephonyConfigLocationsByLocationId, `{"outsideDialDigit":""}`, "", "outsideDialDigit", RuleClearNull},
		{CallingPutTelephonyConfigLocationsByLocationId, `{"externalCallerIdName":null}`, "", "externalCallerIdName", RuleClearNever},
		{CcPostOrganizationByOrgidDialNumber, `{"extension":"1"}`, "", "entryPointId", RuleRequired},
		{CcPutOrganizationByOrgidDialNumberById, `{"extension":"1"}`, "", "entryPointId", RuleRequired},
	}
	for _, tc := range cases {
		p := find(check(t, tc.op, tc.body, tc.prior), tc.path, tc.rule)
		if p == nil || !p.Tested() {
			t.Errorf("%s: no tested %s problem at %s", tc.op.ID, tc.rule, tc.path)
		}
	}
}

func TestGeneratedFactsDropWhatWebexDoesNotRequire(t *testing.T) {
	cases := []struct {
		op         *Operation
		body, path string
	}{
		{CcPostOrganizationByOrgidSkill, `{"name":"s","active":true,"skillType":"TEXT"}`, "serviceLevelThreshold"},
		{CcPutOrganizationByOrgidSkillById, `{"name":"s","active":true,"skillType":"TEXT"}`, "serviceLevelThreshold"},
		{CcPostOrganizationByOrgidDialNumber, `{"entryPointId":"e","extension":"1"}`, "entryPointName"},
		{CcPutOrganizationByOrgidDialNumberById, `{"entryPointId":"e","extension":"1"}`, "entryPointName"},
	}
	for _, tc := range cases {
		if p := find(check(t, tc.op, tc.body, ""), tc.path, RuleRequired); p != nil {
			t.Errorf("%s: %s reported as required", tc.op.ID, tc.path)
		}
	}
}

// A full update sends back what a read gave, the fields Webex sets included.
func TestGeneratedFactsLetAnUpdateSendBackWhatWebexSets(t *testing.T) {
	read := `{"name":"n","active":true,"defaultCode":false,"workTypeCode":"IDLE_CODE","workTypeId":"w","createdTime":1,"lastUpdatedTime":2}`
	for _, op := range []*Operation{CcPutOrganizationByOrgidAuxiliaryCodeById, CcPutOrganizationByOrgidAddressBookByAddressBookIdEntryById} {
		for _, path := range []string{"createdTime", "lastUpdatedTime"} {
			if p := find(check(t, op, read, ""), path, RuleReadOnly); p != nil {
				t.Errorf("%s: %s reported: %s", op.ID, path, p)
			}
			if f := op.BodyFacts.field(path); f == nil || f.Computed != ComputedAlways || f.Evidence[RuleComputed] == "" {
				t.Errorf("%s: %s is not a tested computed field: %+v", op.ID, path, f)
			}
		}
	}
	if f := CcPostOrganizationByOrgidSkill.BodyFacts.field("serviceLevelThreshold"); f == nil || f.Computed != ComputedDefault {
		t.Errorf("skill serviceLevelThreshold: %+v", f)
	}
}

func TestOnlyFactsABodyCanBreakAreChecked(t *testing.T) {
	for _, r := range []Rule{RuleRequired, RuleReadOnly, RuleNotNull, RuleClearNever, RuleClearNull, RuleWriteEnum, RulePattern, RuleImmutable} {
		if !r.Checked() {
			t.Errorf("%s is not checked", r)
		}
	}
	for _, r := range []Rule{RuleClearEither, RuleWriteOnly, RuleComputed, RuleRef, RuleReadAs, RuleOmitted, RuleWhole} {
		if r.Checked() {
			t.Errorf("%s is checked", r)
		}
	}
}
