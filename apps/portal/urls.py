from django.urls import path

from . import views

app_name = "portal"

urlpatterns = [
    path("portal", views.PortalView.as_view()),
    path("portal/all_application/<int:current_page>/<int:page_size>", views.PortalApplicationView.as_view()),
    path("portal/category", views.PortalCategoryView.as_view()),
    path("portal/category/options", views.PortalCategoryOptionView.as_view()),
    path("portal/category/sort", views.PortalCategorySortView.as_view()),
    path("portal/category/<str:category_id>", views.PortalCategoryOperateView.as_view()),
    path(
        "portal/category/<str:category_id>/applications/link",
        views.PortalCategoryApplicationView.as_view(),
    ),
    path(
        "portal/category/<str:category_id>/applications/unlink",
        views.PortalCategoryApplicationUnlinkView.as_view(),
    ),
]
