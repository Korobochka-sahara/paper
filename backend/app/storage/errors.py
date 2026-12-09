# Ошибки, которые могут возникнуть

class ProductConflictError(Exception):
    pass


class HouseholdNotFoundError(Exception):
    pass


class HouseholdMemberNotFoundError(HouseholdNotFoundError):
    pass


class HouseholdPermissionError(Exception):
    pass


class HouseholdConflictError(Exception):
    pass


class TrackedProductNotFoundError(Exception):
    pass


class TrackedProductConflictError(Exception):
    pass


class ProductNotFoundError(Exception):
    pass


class InventoryConflictError(Exception):
    pass


class InventoryNotFoundError(Exception):
    pass

class RefreshTokenConflictError(Exception):
    pass
