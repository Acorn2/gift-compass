package main

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"

	"github.com/stretchr/testify/require"
)

// Exercise the real router and SDK entirely in memory, with no browser or account.
func TestGiftReadOnly(t *testing.T) {
	const key = "fixture"
	require.True(t, giftLocalConfig("127.0.0.1:18060", key))
	require.True(t, giftLocalConfig("[::1]:18060", key))
	require.False(t, giftLocalConfig(":18060", key))
	require.False(t, giftLocalConfig("0.0.0.0:18060", key))
	require.False(t, giftLocalConfig("127.0.0.1:18060", ""))

	router := setupRoutes(NewAppServer(nil, key))
	require.Len(t, router.Routes(), 2)
	require.Len(t, setupRoutes(NewAppServer(nil, "")).Routes(), 1)
	request := func(method, path, bearer string) *httptest.ResponseRecorder {
		req := httptest.NewRequest(method, path, strings.NewReader(`{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}`))
		req.Header.Set("Content-Type", "application/json")
		req.Header.Set("Accept", "application/json, text/event-stream")
		if bearer != "" {
			req.Header.Set("Authorization", "Bearer "+bearer)
		}
		w := httptest.NewRecorder()
		router.ServeHTTP(w, req)
		require.Empty(t, w.Header().Get("Access-Control-Allow-Origin"))
		return w
	}
	require.Equal(t, http.StatusOK, request("GET", "/health", "").Code)
	require.Equal(t, http.StatusUnauthorized, request("POST", "/mcp", "").Code)
	require.Equal(t, http.StatusUnauthorized, request("POST", "/mcp", "wrong").Code)
	require.Equal(t, http.StatusNotFound, request("POST", "/api/v1/publish", key).Code)
	require.Equal(t, http.StatusNotFound, request("DELETE", "/api/v1/login/cookies", key).Code)
	w := request("POST", "/mcp", key)
	require.Equal(t, http.StatusOK, w.Code)
	var response struct {
		Result struct{ Tools []struct{ Name string } }
	}
	require.NoError(t, json.Unmarshal(w.Body.Bytes(), &response))
	var names []string
	for _, tool := range response.Result.Tools {
		names = append(names, tool.Name)
	}
	require.ElementsMatch(t, []string{"check_login_status", "search_feeds", "get_feed_detail"}, names)
}
