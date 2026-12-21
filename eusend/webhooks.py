from typing import Any, Dict, List, cast
from urllib.parse import quote

from eusend._compat import NotRequired, TypedDict

from eusend.models import Webhook, WebhookDelivery
from eusend.request import Request


class Webhooks:
    class CreateParams(TypedDict):
        url: str
        events: List[str]

    class CreateResponse(Webhook):
        secret: str

    class UpdateParams(TypedDict):
        url: NotRequired[str]
        events: NotRequired[List[str]]
        enabled: NotRequired[bool]
        """``False`` pauses the endpoint; ``True`` re-enables a paused or auto-disabled one."""

    class TestResponse(TypedDict):
        id: str

    class SecretResponse(TypedDict):
        secret: str

    class RedeliverResponse(TypedDict):
        id: str
        """The delivery id, unchanged: the redelivery repeats the original ``webhook-id``."""

    class RedeliverFailedParams(TypedDict):
        since: str
        """ISO 8601 time with an offset. Failed deliveries created at or after it are queued."""

    class RedeliverFailedResponse(TypedDict):
        queued: int
        """Deliveries queued by this call, at most 1,000, oldest first."""
        remaining: int
        """Failed deliveries in the range still waiting. Call again to queue the next batch."""

    class WebhookWithDeliveries(Webhook):
        deliveries: List[WebhookDelivery]

    @classmethod
    def create(cls, params: "Webhooks.CreateParams") -> "Webhooks.CreateResponse":
        """Create a webhook. Events are ``email.sent``, ``email.delivered``,
        ``email.delivery_delayed``, ``email.bounced``, ``email.complained``,
        ``email.opened``, ``email.clicked``, ``email.failed``, ``email.suppressed``,
        ``email.received``, ``contact.unsubscribed`` and
        ``account.reputation_changed``; pass
        ``{"events": ["*"]}`` to subscribe
        to every event. Store the returned ``secret`` securely; ``get_secret`` reads it again."""
        return Request[Webhooks.CreateResponse](
            path="/webhooks", params=cast(Dict[str, Any], params), verb="post"
        ).perform_with_content()

    @classmethod
    def list(cls) -> List[Webhook]:
        resp = Request[Dict[str, Any]](path="/webhooks", verb="get").perform_with_content()
        return cast(List[Webhook], resp["data"])

    @classmethod
    def get(cls, webhook_id: str) -> "Webhooks.WebhookWithDeliveries":
        """Get a webhook including its recent deliveries."""
        return Request[Webhooks.WebhookWithDeliveries](
            path=f"/webhooks/{webhook_id}", verb="get"
        ).perform_with_content()

    @classmethod
    def update(cls, webhook_id: str, params: "Webhooks.UpdateParams") -> Webhook:
        return Request[Webhook](
            path=f"/webhooks/{webhook_id}", params=cast(Dict[str, Any], params), verb="patch"
        ).perform_with_content()

    @classmethod
    def test(cls, webhook_id: str) -> "Webhooks.TestResponse":
        """Send one signed ``webhook.test`` event to the endpoint. Works on a disabled
        endpoint, so a fix can be confirmed before enabling it again."""
        return Request[Webhooks.TestResponse](
            path=f"/webhooks/{webhook_id}/test", verb="post"
        ).perform_with_content()

    @classmethod
    def get_secret(cls, webhook_id: str) -> "Webhooks.SecretResponse":
        """The endpoint's current signing secret."""
        return Request[Webhooks.SecretResponse](
            path=f"/webhooks/{webhook_id}/secret", verb="get"
        ).perform_with_content()

    @classmethod
    def rotate_secret(cls, webhook_id: str) -> "Webhooks.CreateResponse":
        """Replace the signing secret and return the webhook with the new one. Takes effect
        immediately — the previous secret stops verifying."""
        return Request[Webhooks.CreateResponse](
            path=f"/webhooks/{webhook_id}/rotate-secret", verb="post"
        ).perform_with_content()

    @classmethod
    def redeliver(cls, webhook_id: str, delivery_id: str) -> "Webhooks.RedeliverResponse":
        """Send a failed or delivered delivery to the endpoint again, attempted once. It keeps
        its ``webhook-id``, so a handler that deduplicates on it processes the event once.
        Needs a live full-access key; refused with ``CONFLICT`` while the endpoint is disabled."""
        path = (
            f"/webhooks/{quote(webhook_id, safe='')}"
            f"/deliveries/{quote(delivery_id, safe='')}/redeliver"
        )
        return Request[Webhooks.RedeliverResponse](path=path, verb="post").perform_with_content()

    @classmethod
    def redeliver_failed(
        cls, webhook_id: str, params: "Webhooks.RedeliverFailedParams"
    ) -> "Webhooks.RedeliverFailedResponse":
        """Queue every failed delivery since ``since`` again, oldest first, up to 1,000 per
        call. Call again while ``remaining`` is above zero. Skips test events and event types
        the endpoint no longer subscribes to."""
        return Request[Webhooks.RedeliverFailedResponse](
            path=f"/webhooks/{quote(webhook_id, safe='')}/deliveries/redeliver",
            params=cast(Dict[str, Any], params),
            verb="post",
        ).perform_with_content()

    @classmethod
    def remove(cls, webhook_id: str) -> None:
        Request(path=f"/webhooks/{webhook_id}", verb="delete").perform()
