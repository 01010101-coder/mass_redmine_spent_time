import logging

import pytest
from pytest_bdd import scenarios

pytest_plugins = ["tests.bdd.steps.time_tracking_upload_parse_steps"]


@pytest.fixture(autouse=True)
def _capture_time_tracking_service_logs(caplog):
    caplog.set_level(logging.INFO, logger="app.time_tracking.services")


scenarios("../../docs/bdd/time_tracking_upload_parse.feature")
