from django.contrib.admin.options import ModelAdmin
from django.contrib.admin.views.main import SEARCH_VAR, ChangeList
from django.core.exceptions import PermissionDenied
from django.core.paginator import InvalidPage, Paginator
from django.utils.functional import cached_property

from haystack import connections
from haystack.constants import DEFAULT_ALIAS
from haystack.query import SearchQuerySet


class SearchChangeList(ChangeList):
    def __init__(self, *args, **kwargs):
        self._haystack_connection = kwargs.pop("haystack_connection", None)
        super().__init__(*args, **kwargs)

    @property
    def haystack_connection(self):
        if self._haystack_connection is not None:
            return self._haystack_connection
        return getattr(self.model_admin, "haystack_connection", DEFAULT_ALIAS)

    @cached_property
    def search_results(self):
        return (
            SearchQuerySet(self.haystack_connection)
            .models(self.model)
            .auto_query(self.query)
        )

    @cached_property
    def matching_pks(self):
        # Django asks for the queryset twice when handling an action.
        return [result.pk for result in self.search_results]

    def get_queryset(self, request, **kwargs):
        queryset = super().get_queryset(request, **kwargs)
        if SEARCH_VAR in request.GET and "action" in request.POST:
            # Limit select-across actions to matches, including those on other pages.
            queryset = queryset.filter(pk__in=self.matching_pks)
        return queryset

    def get_results(self, request):
        if SEARCH_VAR not in request.GET:
            return super().get_results(request)

        # Search results are a list, not a queryset suitable for a model formset.
        self.list_editable = ()
        sqs = self.search_results.load_all()

        paginator = Paginator(sqs, self.list_per_page)
        # Get the number of objects, with admin filters applied.
        result_count = paginator.count
        full_result_count = (
            SearchQuerySet(self.haystack_connection).models(self.model).all().count()
        )

        can_show_all = result_count <= self.list_max_show_all
        multi_page = result_count > self.list_per_page

        # Get the list of objects to display on this page.
        try:
            result_list = paginator.page(self.page_num).object_list
            # Grab just the Django models, since that's what everything else is
            # expecting.
            result_list = [result.object for result in result_list]
        except InvalidPage:
            result_list = ()

        self.show_admin_actions = not self.model_admin.show_full_result_count or bool(
            full_result_count
        )
        self.result_count = result_count
        self.full_result_count = full_result_count
        self.result_list = result_list
        self.can_show_all = can_show_all
        self.multi_page = multi_page
        self.paginator = paginator


class SearchModelAdminMixin:
    # haystack connection to use for searching
    haystack_connection = DEFAULT_ALIAS

    def get_changelist(self, request, **kwargs):
        if not self.has_change_permission(request, None):
            raise PermissionDenied
        if SEARCH_VAR in request.GET:
            index = connections[self.haystack_connection].get_unified_index()
            if self.model in index.get_indexed_models():
                return SearchChangeList
        return super().get_changelist(request, **kwargs)

    def get_search_results(self, request, queryset, search_term):
        if (
            SEARCH_VAR in request.GET
            and self.get_changelist(request) is SearchChangeList
        ):
            # Applying the ORM search too can discard matches from indexed fields.
            return queryset, False
        return super().get_search_results(request, queryset, search_term)


class SearchModelAdmin(SearchModelAdminMixin, ModelAdmin):
    pass
