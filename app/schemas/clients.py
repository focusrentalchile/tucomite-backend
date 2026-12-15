"""HTTP schemas for platform clients."""

from pydantic import BaseModel, Field


class ClientTypeResponse(BaseModel):
    """One catalog client kind (residential / multifamily)."""

    client_type_id: str
    client_type: str
    created_at: str | None = None
    updated_at: str | None = None


class ClientTypeListResponse(BaseModel):
    """Client type collection."""

    items: list[ClientTypeResponse]


class ClientResponse(BaseModel):
    """One client, its administrator email, and license window."""

    id: str
    name: str
    admin_user_id: str
    admin_email: str
    address: str = ""
    responsible_name: str = ""
    responsible_rut: str = ""
    building_rut: str = ""
    client_type_id: str = "residential"
    client_type: str = "residential"
    license_starts_at: str | None = None
    license_ends_at: str | None = None
    license_status: str | None = None
    email_sent: bool | None = None
    email_error: str | None = None


class ClientListResponse(BaseModel):
    """Client collection."""

    items: list[ClientResponse]


class CreateClientRequest(BaseModel):
    """Fields to create a client and its administrator."""

    name: str = Field(min_length=1, max_length=160)
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=6, max_length=128)
    address: str = Field(default="", max_length=255)
    responsible_name: str = Field(default="", max_length=160)
    responsible_rut: str = Field(min_length=3, max_length=20)
    building_rut: str = Field(min_length=3, max_length=20)
    client_type_id: str = Field(default="residential", min_length=1, max_length=36)
    license_starts_at: str = Field(min_length=10, max_length=10)
    license_ends_at: str = Field(min_length=10, max_length=10)


class UpdateClientRequest(BaseModel):
    """Fields to update a client and optionally its administrator credentials."""

    name: str = Field(min_length=1, max_length=160)
    email: str = Field(min_length=3, max_length=255)
    password: str | None = Field(default=None, min_length=6, max_length=128)
    address: str = Field(default="", max_length=255)
    responsible_name: str = Field(default="", max_length=160)
    responsible_rut: str = Field(min_length=3, max_length=20)
    building_rut: str = Field(min_length=3, max_length=20)
    client_type_id: str = Field(default="residential", min_length=1, max_length=36)
    license_starts_at: str = Field(min_length=10, max_length=10)
    license_ends_at: str = Field(min_length=10, max_length=10)
