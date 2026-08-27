# Utilities package

def paginate(query, page: int = 1, page_size: int = 20):
    """Return a slice of a SQLAlchemy query for pagination."""
    return query.offset((page - 1) * page_size).limit(page_size).all()
