package search

import (
	"strings"
	"testing"
)

// The fields are those each dataset's filter type had in December 2026.
func TestAgentAndQueueFiltersUseEachDatasetsFields(t *testing.T) {
	cases := []struct {
		queryType      QueryType
		agent, queue   string
		wantAgentField string
		wantQueueField string
	}{
		{QueryTask, "a1", "q1", `owner: { id: { equals: "a1" } }`, `lastQueue: { id: { equals: "q1" } }`},
		{QueryTaskDetails, "a1", "q1", `owner: { id: { equals: "a1" } }`, `lastQueue: { id: { equals: "q1" } }`},
		{QueryTaskLegDetails, "a1", "q1", `owner: { id: { equals: "a1" } }`, `queue: { id: { equals: "q1" } }`},
		{QueryAgentSession, "a1", "", `agentId: { equals: "a1" }`, ""},
	}
	for _, tc := range cases {
		got, err := BuildFilter(tc.queryType, "", "", "", tc.agent, tc.queue, "")
		if err != nil {
			t.Fatalf("%s: %v", tc.queryType, err)
		}
		for _, want := range []string{tc.wantAgentField, tc.wantQueueField} {
			if !strings.Contains(got, want) {
				t.Errorf("%s: filter %s lacks %s", tc.queryType, got, want)
			}
		}
	}
}

func TestAFilterADatasetCannotTakeIsRefused(t *testing.T) {
	for _, tc := range []struct {
		queryType    QueryType
		agent, queue string
		flag         string
	}{
		{QueryAgentSession, "", "q1", "--queue-id"},
		{QueryFlowInteractions, "a1", "", "--agent-id"},
		{QueryFlowTraceEvents, "", "q1", "--queue-id"},
	} {
		_, err := BuildFilter(tc.queryType, "", "", "", tc.agent, tc.queue, "")
		if err == nil || !strings.Contains(err.Error(), tc.flag) {
			t.Errorf("%s: err %v, want one naming %s", tc.queryType, err, tc.flag)
		}
	}
}
