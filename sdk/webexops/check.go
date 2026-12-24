package webexops

import (
	"bytes"
	"encoding/json"
	"fmt"
	"reflect"
	"regexp"
	"strings"
)

// Rule names a fact about a body that a body can break.
type Rule string

const (
	RuleRequired     Rule = "required"
	RuleRequiredWhen Rule = "required-when"
	RuleReadOnly     Rule = "read-only"
	RuleNotNull      Rule = "not-null"
	RuleClearNever   Rule = "clear-never"
	RuleClearNull    Rule = "clear-null"

	// RuleClearEither keys the evidence that null or "" clears a field; no body
	// breaks it.
	RuleClearEither Rule = "clear-either"
	RuleWriteEnum   Rule = "write-enum"
	RulePattern     Rule = "pattern"
	RuleImmutable   Rule = "immutable"

	// These key the evidence of facts that say how Webex treats a field; no body
	// breaks them.
	RuleWriteOnly Rule = "write-only"
	RuleComputed  Rule = "computed"
	RuleRef       Rule = "ref"
	RuleReadAs    Rule = "read-as"
	RuleOmitted   Rule = "omitted"
	RuleWhole     Rule = "whole"
)

// Checked reports whether Check reports bodies that break a fact of this rule.
func (r Rule) Checked() bool {
	switch r {
	case RuleClearEither, RuleWriteOnly, RuleComputed, RuleRef, RuleReadAs, RuleOmitted, RuleWhole:
		return false
	}
	return true
}

// Problem is a way a body breaks a fact about its operation.
type Problem struct {
	// Path is the field, with the index of each list item, as in
	// overrides[0]/type.
	Path string
	Rule Rule

	// Message says what is wrong and what to do, in plain words.
	Message string

	// Evidence is how the fact was found: its probe script, or the change that
	// measured it. It is empty for a fact only Cisco's spec states, which Webex
	// may not hold to.
	Evidence string
}

// Tested reports whether a live test confirmed the fact the problem breaks.
func (p Problem) Tested() bool { return p.Evidence != "" }

func (p Problem) String() string {
	if p.Tested() {
		return fmt.Sprintf("%s (tested: %s)", p.Message, p.Evidence)
	}
	return p.Message
}

// Check reports how a JSON body breaks the operation's BodyFacts. It sends
// nothing. prior is the object as last read, for rules that compare a write with
// it, such as a value that cannot change; nil leaves those rules out.
//
// A required field is one the body must hold, null included, as in JSON Schema;
// NotNull says when null is refused. A field only Cisco's spec requires is not
// checked on a PATCH, or on a PUT that keeps the fields it leaves out, since
// those bodies are partial; a required field a live test confirmed is checked on
// every write. An empty or null body is checked as an empty object.
func (op *Operation) Check(body, prior []byte) ([]Problem, error) {
	facts := op.BodyFacts
	if facts == nil {
		return nil, nil
	}
	var doc any
	if len(bytes.TrimSpace(body)) > 0 {
		if err := json.Unmarshal(body, &doc); err != nil {
			return nil, fmt.Errorf("%s: the body is not JSON: %w", op.ID, err)
		}
	}
	if doc == nil {
		doc = map[string]any{}
	}
	var before any
	if prior != nil {
		if err := json.Unmarshal(prior, &before); err != nil {
			return nil, fmt.Errorf("%s: the prior object is not JSON: %w", op.ID, err)
		}
	}
	var problems []Problem
	add := func(path string, rule Rule, evidence, format string, args ...any) {
		problems = append(problems, Problem{Path: path, Rule: rule, Message: fmt.Sprintf(format, args...), Evidence: evidence})
	}

	partial := op.Method == "PATCH" || op.Put == PutKeepOmitted
	for _, path := range facts.Required {
		evidence := facts.RequiredEvidence[path]
		if partial && evidence == "" {
			continue
		}
		hint := ""
		if f := facts.field(path); f != nil && len(f.WriteEnum) > 0 {
			hint = " Give " + oneOf(f.WriteEnum) + "."
		}
		visit(doc, path, func(shown string, parent map[string]any, name string) {
			if _, ok := parent[name]; !ok {
				add(shown, RuleRequired, evidence, "%s is required.%s", shown, hint)
			}
		})
	}

	fields, _ := doc.(map[string]any)
	for _, w := range facts.RequiredWhen {
		value, _ := fields[w.Field].(string)
		if !contains(w.In, value) {
			continue
		}
		for _, name := range w.Required {
			if empty(fields[name]) {
				add(name, RuleRequiredWhen, w.Evidence, "%s is required when %s is %s.", name, w.Field, value)
			}
		}
	}

	for _, f := range facts.Fields {
		f := f
		visit(doc, f.Path, func(shown string, parent map[string]any, name string) {
			v, present := parent[name]
			if !present {
				return
			}
			s, isString := v.(string)
			switch {
			case f.ReadOnly:
				add(shown, RuleReadOnly, f.Evidence[RuleReadOnly], "%s is read-only: Webex sets it, so leave it out of the body.", shown)
			case f.NotNull && v == nil:
				add(shown, RuleNotNull, f.Evidence[RuleNotNull], "%s must not be null: send an empty value, such as [], or leave it out.", shown)
			case f.Clear == ClearNever && (v == nil || (isString && s == "")):
				add(shown, RuleClearNever, f.Evidence[RuleClearNever],
					`%s can't be cleared: Webex refuses "" and null for it, or keeps its value. Leave it out, or give a value.`, shown)
			case f.Clear == ClearNull && isString && s == "":
				add(shown, RuleClearNull, f.Evidence[RuleClearNull], `%s is "": Webex refuses "" for it; send null to clear it.`, shown)
			}
			// A null is a missing value, which Required reports.
			if v != nil && len(f.WriteEnum) > 0 && !(isString && contains(f.WriteEnum, s)) {
				add(shown, RuleWriteEnum, f.Evidence[RuleWriteEnum], "%s is %s; a write takes only %s.", shown, jsonText(v), oneOf(f.WriteEnum))
			}
			if isString && f.Pattern != "" {
				if re, err := regexp.Compile(f.Pattern); err == nil && !re.MatchString(s) {
					add(shown, RulePattern, f.Evidence[RulePattern], "%s is %q, which does not match the pattern %s.", shown, s, f.Pattern)
				}
			}
		})
		if f.Immutable && before != nil && !strings.Contains(f.Path, "[]") {
			old, hadOld := lookup(before, f.Path)
			now, hasNow := lookup(doc, f.Path)
			if hadOld && hasNow && !reflect.DeepEqual(old, now) {
				add(f.Path, RuleImmutable, f.Evidence[RuleImmutable],
					"%s can't change after it is created: it is %s. Leave it out, or send it unchanged.", f.Path, jsonText(old))
			}
		}
	}
	return problems, nil
}

func (f *BodyFacts) field(path string) *FieldFacts {
	for i := range f.Fields {
		if f.Fields[i].Path == path {
			return &f.Fields[i]
		}
	}
	return nil
}

// visit calls fn with each object that holds the field a path names, such as
// each item of overrides for overrides[]/type, and the field's name. shown is
// the path with each item's index.
func visit(v any, path string, fn func(shown string, parent map[string]any, name string)) {
	var walk func(v any, segments []string, shown string)
	walk = func(v any, segments []string, shown string) {
		first := segments[0]
		if len(segments) == 1 {
			if parent, ok := v.(map[string]any); ok {
				fn(shown+first, parent, first)
			}
			return
		}
		name, list := strings.CutSuffix(first, "[]")
		child := v
		if name != "" {
			parent, ok := v.(map[string]any)
			if !ok {
				return
			}
			child = parent[name]
		}
		if !list {
			walk(child, segments[1:], shown+name+"/")
			return
		}
		items, _ := child.([]any)
		for i, item := range items {
			walk(item, segments[1:], fmt.Sprintf("%s%s[%d]/", shown, name, i))
		}
	}
	walk(v, strings.Split(path, "/"), "")
}

// lookup is the value at a path with no lists in it.
func lookup(v any, path string) (any, bool) {
	for _, name := range strings.Split(path, "/") {
		fields, ok := v.(map[string]any)
		if !ok {
			return nil, false
		}
		if v, ok = fields[name]; !ok {
			return nil, false
		}
	}
	return v, true
}

func empty(v any) bool {
	switch v := v.(type) {
	case nil:
		return true
	case string:
		return v == ""
	case []any:
		return len(v) == 0
	}
	return false
}

func contains(values []string, v string) bool {
	for _, x := range values {
		if x == v {
			return true
		}
	}
	return false
}

// oneOf lists values as "A, B or C".
func oneOf(values []string) string {
	if len(values) == 1 {
		return values[0]
	}
	return strings.Join(values[:len(values)-1], ", ") + " or " + values[len(values)-1]
}

func jsonText(v any) string {
	data, _ := json.Marshal(v)
	return string(data)
}
