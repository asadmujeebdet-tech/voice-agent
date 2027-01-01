from .field_catalog import CatalogStore


def retrieve_fields(store, source, resource, text, limit=15):
    return store.search(source, resource, text, limit=limit)
