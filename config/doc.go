// Package config is for Webex configuration knowledge that sits above single API
// calls and that more than one program needs: adapters that read or write one
// object through several routes, named live checks of an organization, and the
// write primitives built on them. It may import the sdk module and the standard
// library, never the CLI. Single API calls belong in the sdk module.
package config
