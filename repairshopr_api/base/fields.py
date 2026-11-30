from collections.abc import Callable
from datetime import date, datetime
from typing import TYPE_CHECKING

from repairshopr_api.base.model import BaseModel
from repairshopr_api.converters.strings import snake_case
from repairshopr_api.type_defs import JsonObject, QueryParams, is_json_object

if TYPE_CHECKING:
    from repairshopr_api.client import Client

ID_SUFFIX = "_id"
PLURAL_SUFFIX = "s"


def _client_of(instance: BaseModel) -> "Client":
    client = instance.rs_client
    if client is None:
        raise AttributeError(f"{type(instance).__name__} has no RepairShopr client; create a Client first.")
    return client


def related_field(
    model_cls: type[BaseModel],
) -> Callable[[Callable[..., BaseModel]], property]:
    def build_id_key(default_key: str | None) -> str:
        return default_key if default_key else f"{model_cls.__name__.lower()}{ID_SUFFIX}"

    def fetch_single_related_model(instance: BaseModel, model_id: int) -> BaseModel | None:
        return _client_of(instance).get_model_by_id(model_cls, model_id) if model_id else None

    def fetch_multiple_related_models(instance: BaseModel, model_ids: list[int]) -> list[JsonObject]:
        valid_model_ids = [model_id for model_id in model_ids if model_id]
        return [_client_of(instance).fetch_from_api_by_id(model_cls, model_id) for model_id in valid_model_ids]

    def fetch_related_models_by_parent(instance: BaseModel, query_params: QueryParams) -> list[JsonObject]:
        def normalize_related_payload(candidate: object) -> JsonObject | None:
            if not isinstance(candidate, dict):
                return None

            normalized: JsonObject = {}
            for key, value in candidate.items():
                if not isinstance(key, str):
                    return None

                if isinstance(value, (datetime, date)):
                    normalized[key] = value.isoformat()
                else:
                    normalized[key] = value

            return normalized if is_json_object(normalized) else None

        # A bulk feed can contain some, but not all, children of this parent.
        # Always read the parent-filtered feed before replacing its relations.
        client = _client_of(instance)
        related_models: list[JsonObject] = []
        page = 1
        while True:
            page_params = dict(query_params)
            if page > 1:
                page_params["page"] = page

            results, meta_data = client.fetch_from_api(
                snake_case(model_cls.__name__),
                params=page_params,
                use_cache="invoice_id" not in query_params,
            )

            for result in results:
                normalized_result = normalize_related_payload(result)
                if normalized_result is None:
                    continue

                result_id = normalized_result.get("id")
                if isinstance(result_id, int):
                    cache_key = f"{model_cls.__name__.lower()}_{result_id}"
                    # noinspection PyProtectedMember
                    client._cache[cache_key] = normalized_result
                related_models.append(normalized_result)

            if not isinstance(meta_data, dict):
                break

            total_pages = meta_data.get("total_pages")
            if not isinstance(total_pages, int) or page >= total_pages:
                break
            page += 1

        return related_models

    def decorator(_f: Callable[..., BaseModel]) -> property:
        def wrapper(instance: BaseModel, id_key: str | None = None) -> BaseModel | list[JsonObject] | None:
            id_key = build_id_key(id_key)

            if hasattr(instance, id_key):
                model_id = getattr(instance, id_key)
                return fetch_single_related_model(instance, model_id)

            else:
                model_ids = getattr(instance, f"{id_key}{PLURAL_SUFFIX}", [])

                if model_ids:
                    return fetch_multiple_related_models(instance, model_ids)

                query_params: QueryParams = {f"{type(instance).__name__.lower()}{ID_SUFFIX}": getattr(instance, "id", None)}
                return fetch_related_models_by_parent(instance, query_params)

        return property(wrapper)

    return decorator
