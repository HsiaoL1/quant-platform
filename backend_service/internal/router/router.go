package router

import (
	"net/http"

	"github.com/gin-gonic/gin"

	"backend_service/internal/handlers"
	"backend_service/internal/service"
)

// SetupRoutes builds the HTTP router for the API server.
func SetupRoutes(userSvc *service.UserService) *gin.Engine {
	r := gin.Default()

	r.GET("/healthz", func(c *gin.Context) {
		c.JSON(http.StatusOK, gin.H{"status": "ok"})
	})

	userHandler := handlers.NewUserHandler(userSvc)
	api := r.Group("/api/v1")
	{
		users := api.Group("/users")
		users.POST("", userHandler.CreateUser)
		users.GET("", userHandler.ListUsers)
		users.GET("/:id", userHandler.GetUser)
		users.PUT("/:id", userHandler.UpdateUser)
		users.DELETE("/:id", userHandler.DeleteUser)
	}

	return r
}
