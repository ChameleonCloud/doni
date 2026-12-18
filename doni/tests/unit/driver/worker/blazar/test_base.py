"""Unit tests for shared BaseBlazarWorker behavior."""

from typing import TYPE_CHECKING
from unittest import mock

from oslo_utils import uuidutils

from doni.driver.worker.blazar import BaseBlazarWorker
from doni.objects.hardware import Hardware
from doni.tests.unit import utils
from doni.worker import WorkerResult

if TYPE_CHECKING:
    from doni.common.context import RequestContext

TEST_BLAZAR_RESOURCE_ID = uuidutils.generate_uuid()
TEST_HARDWARE_UUID = uuidutils.generate_uuid()


class DummyBlazarWorker(BaseBlazarWorker):
    resource_path = "/resources"
    resource_type = "resource"

    @classmethod
    def expected_state(cls, hardware: "Hardware", state: dict) -> dict:
        return {**state, **hardware.properties}


def _stub_blazar_resource(mocker, existing_resource: dict) -> list:
    """Stub Blazar for an existing resource and return recorded PUT bodies."""
    put_bodies = []

    def _handle_request(path, method=None, json=None, **kwargs):
        if method == "get" and path == f"/resources/{TEST_BLAZAR_RESOURCE_ID}":
            return utils.MockResponse(200, {"resource": existing_resource})
        if method == "put" and path == f"/resources/{TEST_BLAZAR_RESOURCE_ID}":
            put_bodies.append(json)
            return utils.MockResponse(
                200,
                {
                    "resource": {
                        "id": TEST_BLAZAR_RESOURCE_ID,
                        "updated_at": "fake-updated_at",
                    }
                },
            )
        if method == "get" and path == "/leases":
            return utils.MockResponse(200, {"leases": []})
        raise NotImplementedError(f"Unexpected request: {method} {path}")

    mock_adapter = mock.MagicMock()
    mock_adapter.request.side_effect = _handle_request
    mocker.patch(
        "doni.driver.worker.blazar._get_blazar_adapter",
        return_value=mock_adapter,
    )
    return put_bodies


def test_update_sends_only_changed_fields(mocker, admin_context: "RequestContext"):
    """Send added and modified fields; omit unchanged ones to avoid lease 409s."""
    existing_resource = {
        "id": TEST_BLAZAR_RESOURCE_ID,
        "uid": TEST_HARDWARE_UUID,
        "label": "old",
    }
    hardware = Hardware(
        **utils.get_test_hardware(
            uuid=TEST_HARDWARE_UUID,
            properties={
                "uid": TEST_HARDWARE_UUID,  # unchanged
                "label": "new",  # modified
                "feature": "True",  # added
            },
        )
    )
    put_bodies = _stub_blazar_resource(mocker, existing_resource)

    result = DummyBlazarWorker().process(
        context=admin_context,
        hardware=hardware,
        state_details={"blazar_resource_id": TEST_BLAZAR_RESOURCE_ID},
    )

    assert isinstance(result, WorkerResult.Success)
    assert put_bodies == [{"label": "new", "feature": "True"}]
