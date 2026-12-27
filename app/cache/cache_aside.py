from fastapi.encoders import jsonable_encoder


def get_or_load(cache, key, loader, ttl=300):
    cached = cache.get(key)

    if cached is not None:
        return cached

    result = jsonable_encoder(loader())

    cache.set(key, result, ttl=ttl)

    return result
