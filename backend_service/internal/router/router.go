package router

import (
	"net/http"

	"github.com/gin-gonic/gin"

	"backend_service/internal/auth"
	"backend_service/internal/handlers"
	"backend_service/internal/service"
)

// SetupRoutes builds the HTTP router for the API server.
func SetupRoutes(
	userSvc *service.UserService,
	authSvc *auth.AuthService,
	backtestHandler *handlers.BacktestHandler,
) *gin.Engine {
	r := gin.Default()

	r.GET("/healthz", func(c *gin.Context) {
		c.JSON(http.StatusOK, gin.H{"status": "ok"})
	})

	authHandler := handlers.NewAuthHandler(authSvc)
	userHandler := handlers.NewUserHandler(userSvc)

	api := r.Group("/api/v1")
	{
		authGroup := api.Group("/auth")
		authGroup.POST("/challenge", authHandler.Challenge)
		authGroup.POST("/login", authHandler.Login)

		protected := api.Group("")
		protected.Use(auth.RequireAuth(authSvc))
		{
			protected.GET("/me", authHandler.Me)

			users := protected.Group("/users")
			users.POST("", userHandler.CreateUser)
			users.GET("", userHandler.ListUsers)
			users.GET("/:id", userHandler.GetUser)
			users.PUT("/:id", userHandler.UpdateUser)
			users.DELETE("/:id", userHandler.DeleteUser)

			if backtestHandler != nil {
				protected.POST("/backtests", backtestHandler.Run)
			}
		}
	}

	return r
}
