package webexapi

import (
	"encoding/json"
	"fmt"
	"net/url"
	"strings"
)

// RefusedError is a successful answer that lists items Webex refused, such as dial
// patterns, while it applied the others in the same request. The Response is
// returned with it. Sending the request again applies nothing new: change the
// refused items, and send only those.
type RefusedError struct {
	// Operation names the call: its method and path, or the operation's ID when
	// it was sent from the operation table.
	Operation string

	// Status is the answer's status, such as 206.
	Status int

	Refused []Refusal
}

// Refusal is one item Webex refused.
type Refusal struct {
	// Name is how the answer names the item, and Message why Webex refused it.
	Name, Message string
}

func (e *RefusedError) Error() string {
	items := make([]string, len(e.Refused))
	for i, r := range e.Refused {
		items[i] = r.Name
		if r.Message != "" {
			items[i] += " (" + r.Message + ")"
		}
	}
	return fmt.Sprintf("%s answered %d but refused %d of the items it was sent, and applied the others: %s",
		e.Operation, e.Status, len(e.Refused), strings.Join(items, "; "))
}

// refusedRoute is a write whose successful answer lists the items Webex refused:
// list is the answer's list, and name and message the fields of each item, each
// a path of field names separated by /.
type refusedRoute struct {
	route
	list, name, message string
}

// checkRefused returns a *RefusedError when a write's answer lists refused items,
// for the routes refusedRoutes gives.
func checkRefused(method string, u *url.URL, status int, body []byte) error {
	segments := pathSegments(u)
	for _, r := range refusedRoutes {
		if !r.matches(method, segments) {
			continue
		}
		var answer any
		if json.Unmarshal(body, &answer) != nil {
			return nil
		}
		items, _ := fieldValue(answer, r.list).([]any)
		if len(items) == 0 {
			return nil
		}
		err := &RefusedError{Operation: method + " " + u.Path, Status: status}
		for _, item := range items {
			name, _ := fieldValue(item, r.name).(string)
			message, _ := fieldValue(item, r.message).(string)
			err.Refused = append(err.Refused, Refusal{Name: name, Message: strings.TrimSpace(message)})
		}
		return err
	}
	return nil
}

// fieldValue is the value at a path of field names separated by /, or nil.
func fieldValue(v any, path string) any {
	if path == "" {
		return v
	}
	for _, name := range strings.Split(path, "/") {
		fields, ok := v.(map[string]any)
		if !ok {
			return nil
		}
		v = fields[name]
	}
	return v
}
