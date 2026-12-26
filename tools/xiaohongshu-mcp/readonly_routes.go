// Gift Compass replacement for upstream routes.go. See NOTICE.md.
package main

import (
	"context"
	"net"
	"net/http"
	"strings"

	"github.com/gin-gonic/gin"
	"github.com/modelcontextprotocol/go-sdk/mcp"
)

func giftLocalConfig(address, token string) bool {
	host, port, err := net.SplitHostPort(address)
	return err == nil && port != "" && (host == "127.0.0.1" || host == "::1") && strings.TrimSpace(token) != ""
}

func setupRoutes(app *AppServer) *gin.Engine {
	gin.SetMode(gin.ReleaseMode)
	router := gin.New()
	router.Use(gin.Recovery())
	router.GET("/health", func(c *gin.Context) { c.Status(http.StatusOK) })
	if strings.TrimSpace(app.authToken) == "" {
		return router
	}
	handler := mcp.NewStreamableHTTPHandler(func(*http.Request) *mcp.Server {
		return app.mcpServer
	}, &mcp.StreamableHTTPOptions{Stateless: true, JSONResponse: true})
	router.POST("/mcp", authMiddleware(app.authToken), gin.WrapH(handler))
	return router
}

// Keep the registration list explicit, including when upgrading upstream.
func registerGiftTools(server *mcp.Server, app *AppServer) {
	read := func(name string) *mcp.Tool {
		return &mcp.Tool{Name: name, Annotations: &mcp.ToolAnnotations{ReadOnlyHint: true}}
	}
	mcp.AddTool(server, read("check_login_status"),
		func(ctx context.Context, _ *mcp.CallToolRequest, _ struct{}) (*mcp.CallToolResult, any, error) {
			return convertToMCPResult(app.handleCheckLoginStatus(ctx)), nil, nil
		})
	mcp.AddTool(server, read("search_feeds"),
		func(ctx context.Context, _ *mcp.CallToolRequest, args SearchFeedsArgs) (*mcp.CallToolResult, any, error) {
			return convertToMCPResult(app.handleSearchFeeds(ctx, args)), nil, nil
		})
	mcp.AddTool(server, read("get_feed_detail"),
		func(ctx context.Context, _ *mcp.CallToolRequest, args FeedDetailArgs) (*mcp.CallToolResult, any, error) {
			in := map[string]any{"feed_id": args.FeedID, "xsec_token": args.XsecToken, "load_all_comments": false}
			return convertToMCPResult(app.handleGetFeedDetail(ctx, in)), nil, nil
		})
}
