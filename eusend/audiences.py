from typing import Any, Dict, List, Optional, cast

from eusend._compat import NotRequired, TypedDict

from eusend._util import build_query
from eusend.models import Contact
from eusend.request import Request


class Audiences:
    class Audience(TypedDict):
        id: str
        name: str
        organization_id: str
        created_at: str
        updated_at: str

    class AudienceListItem(TypedDict):
        id: str
        name: str
        created_at: str
        contact_count: int

    class AudienceDetail(TypedDict):
        id: str
        name: str
        created_at: str
        updated_at: str
        contact_count: int

    class UpdateParams(TypedDict):
        name: str

    class CreateContactParams(TypedDict):
        """Fields for a single contact.

        ``properties`` are custom properties merged into the ``{{variable}}`` map when a
        broadcast renders, so ``{"plan": "pro"}`` makes ``{{plan}}`` resolve to ``pro``.
        Values are strings; keys are lowercase letters, digits and underscores, starting
        with a letter (at most 40 characters, 20 properties per contact). ``email``,
        ``name``, ``first_name``, ``last_name``, ``full_name`` and ``unsubscribe_url``
        are built in and cannot be used. Sending them REPLACES the contact's properties.
        """

        email: str
        first_name: NotRequired[str]
        last_name: NotRequired[str]
        properties: NotRequired[Dict[str, str]]

    class BatchContactParams(TypedDict):
        """A contact in a bulk import.

        Adds the two fields that only make sense when migrating a list in from another
        provider. ``unsubscribed`` marks the contact opted out; an import can only ever
        ADD an opt-out, so ``False`` will not re-subscribe somebody who has already
        unsubscribed -- that is a consent decision and stays on ``update_contact``.
        ``created_at`` (ISO 8601) applies on insert only; an existing contact keeps the
        date it already has.

        Unlike ``create_contact``, ``properties`` MERGE into whatever the contact already
        has -- a CSV carrying only ``plan`` will not drop a ``company`` an earlier import
        set. Use ``update_contact`` to replace the whole object.
        """

        email: str
        first_name: NotRequired[str]
        last_name: NotRequired[str]
        unsubscribed: NotRequired[bool]
        created_at: NotRequired[str]
        properties: NotRequired[Dict[str, str]]

    class UpdateContactParams(TypedDict):
        """Fields to change. Omitted keys are left alone.

        ``properties`` REPLACES the contact's custom properties; pass ``{}`` to clear
        them. See :class:`CreateContactParams` for the naming rules.
        """

        first_name: NotRequired[str]
        last_name: NotRequired[str]
        unsubscribed: NotRequired[bool]
        properties: NotRequired[Dict[str, str]]

    class ListContactsParams(TypedDict):
        limit: NotRequired[int]
        cursor: NotRequired[str]
        search: NotRequired[str]
        subscribed: NotRequired[bool]

    class ListContactsResponse(TypedDict):
        data: List[Contact]
        next_cursor: Optional[str]

    class BatchDeleteContactsResponse(TypedDict):
        # May be lower than the number of ids sent -- an id may already be gone, or may
        # belong to a different audience -- so a retry settles at 0 rather than failing.
        deleted: int

    class BatchCreateContactsResponse(TypedDict):
        count: int
        # How many repeated addresses were collapsed to reach ``count`` -- what explains
        # a count lower than the number of rows sent.
        duplicates: int

    # --- Audiences ---------------------------------------------------------

    @classmethod
    def create(cls, name: str) -> "Audiences.Audience":
        return Request[Audiences.Audience](
            path="/audiences", params={"name": name}, verb="post"
        ).perform_with_content()

    @classmethod
    def list(cls) -> List["Audiences.AudienceListItem"]:
        resp = Request[Dict[str, Any]](path="/audiences", verb="get").perform_with_content()
        return cast(List["Audiences.AudienceListItem"], resp["data"])

    @classmethod
    def get(cls, audience_id: str) -> "Audiences.AudienceDetail":
        return Request[Audiences.AudienceDetail](
            path=f"/audiences/{audience_id}", verb="get"
        ).perform_with_content()

    @classmethod
    def update(cls, audience_id: str, params: "Audiences.UpdateParams") -> "Audiences.Audience":
        """Rename an audience."""
        return Request[Audiences.Audience](
            path=f"/audiences/{audience_id}", params=cast(Dict[str, Any], params), verb="patch"
        ).perform_with_content()

    @classmethod
    def remove(cls, audience_id: str) -> None:
        Request(path=f"/audiences/{audience_id}", verb="delete").perform()

    # --- Contacts (nested under an audience) -------------------------------

    @classmethod
    def create_contact(cls, audience_id: str, params: "Audiences.CreateContactParams") -> Contact:
        """Add a contact to an audience, upserting on email."""
        return Request[Contact](
            path=f"/audiences/{audience_id}/contacts",
            params=cast(Dict[str, Any], params),
            verb="post",
        ).perform_with_content()

    @classmethod
    def batch_create_contacts(
        cls, audience_id: str, contacts: List["Audiences.BatchContactParams"]
    ) -> "Audiences.BatchCreateContactsResponse":
        """Upsert up to 1,000 contacts; returns the number written."""
        return Request[Audiences.BatchCreateContactsResponse](
            path=f"/audiences/{audience_id}/contacts/batch",
            params={"contacts": cast(List[Any], contacts)},
            verb="post",
        ).perform_with_content()

    @classmethod
    def batch_delete_contacts(
        cls, audience_id: str, contact_ids: List[str]
    ) -> "Audiences.BatchDeleteContactsResponse":
        """Delete up to 1,000 contacts from an audience by id.

        Not an unsubscribe: it removes them from the audience without adding them to the
        suppression list. Use ``update_contact`` with ``unsubscribed`` to stop mailing
        somebody while keeping the record.
        """
        return Request[Audiences.BatchDeleteContactsResponse](
            path=f"/audiences/{audience_id}/contacts/batch-delete",
            params={"contact_ids": cast(Any, contact_ids)},
            verb="post",
        ).perform_with_content()

    @classmethod
    def list_contacts(
        cls, audience_id: str, params: Optional["Audiences.ListContactsParams"] = None
    ) -> "Audiences.ListContactsResponse":
        path = f"/audiences/{audience_id}/contacts" + build_query(cast(Optional[Dict[str, Any]], params))
        return Request[Audiences.ListContactsResponse](path=path, verb="get").perform_with_content()

    @classmethod
    def get_contact(cls, audience_id: str, contact_id: str) -> Contact:
        return Request[Contact](
            path=f"/audiences/{audience_id}/contacts/{contact_id}", verb="get"
        ).perform_with_content()

    @classmethod
    def update_contact(
        cls, audience_id: str, contact_id: str, params: "Audiences.UpdateContactParams"
    ) -> Contact:
        return Request[Contact](
            path=f"/audiences/{audience_id}/contacts/{contact_id}",
            params=cast(Dict[str, Any], params),
            verb="patch",
        ).perform_with_content()

    @classmethod
    def remove_contact(cls, audience_id: str, contact_id: str) -> None:
        Request(path=f"/audiences/{audience_id}/contacts/{contact_id}", verb="delete").perform()
