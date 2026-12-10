package cc

import (
	"strings"
	"testing"
)

func TestSendTakesItsMessageFromTheArgumentOrTheFlag(t *testing.T) {
	for _, tc := range []struct {
		name string
		args []string
		flag string
		want string
		err  string
	}{
		{"argument", []string{"Where is my order?"}, "", "Where is my order?", ""},
		{"flag", nil, "Where is my order?", "Where is my order?", ""},
		{"both", []string{"a"}, "b", "", "not both"},
		{"neither", nil, "", "", "give the message"},
		{"blank", []string{"  "}, "", "", "empty"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			got, err := sendMessage(tc.args, tc.flag)
			if tc.err != "" {
				if err == nil || !strings.Contains(err.Error(), tc.err) {
					t.Fatalf("err %v, want one containing %q", err, tc.err)
				}
				return
			}
			if err != nil || got != tc.want {
				t.Fatalf("got %q, err %v", got, err)
			}
		})
	}
}

func TestRunRefusesABlankMessageBeforeItStarts(t *testing.T) {
	if err := checkMessages([]string{"Hello", " "}); err == nil || !strings.Contains(err.Error(), "message 2") {
		t.Fatalf("err %v", err)
	}
	if err := checkMessages([]string{"Hello", "Bye"}); err != nil {
		t.Fatal(err)
	}
}
