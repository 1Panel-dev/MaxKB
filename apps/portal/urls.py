from django.urls import path

from . import views

app_name = "portal"

urlpatterns = [
    path("portal", views.PortalView.as_view()),
    path("portal/category", views.PortalCategoryView.as_view()),
    path("portal/category/options", views.PortalCategoryOptionView.as_view()),
    path("portal/category/sort", views.PortalCategorySortView.as_view()),
    path("portal/category/batch_delete", views.PortalCategoryBatchDeleteView.as_view()),
    path("portal/category/<str:category_id>", views.PortalCategoryOperateView.as_view()),
    path(
        "portal/category/<str:category_id>/applications/link/<int:current_page>/<int:page_size>",
        views.PortalCategoryApplicationView.as_view(),
    ),
    path(
        "portal/category/<str:category_id>/applications/link",
        views.PortalCategoryApplicationOperateView.as_view(),
    ),
    path(
        "portal/category/<str:category_id>/applications/unlink/<int:current_page>/<int:page_size>",
        views.PortalCategoryApplicationUnlinkView.as_view(),
    ),
    path(
        "portal/category/<str:category_id>/applications/unlink",
        views.PortalCategoryApplicationUnlinkOperateView.as_view(),
    ),
]
