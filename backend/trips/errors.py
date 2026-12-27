"""Problems the driver can be told about in plain words."""


class TripError(Exception):
    status = 400
    code = "invalid_trip"

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class InvalidTrip(TripError):
    pass


class NoRouteFound(TripError):
    status = 422
    code = "no_route"


class ServiceUnavailable(TripError):
    """A routing, weather or place search service failed or asked us to slow down."""

    status = 503
    code = "service_unavailable"
