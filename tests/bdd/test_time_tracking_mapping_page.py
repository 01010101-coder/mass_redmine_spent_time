pytest_plugins = ["tests.bdd.steps.time_tracking_mapping_page_steps"]

from pytest_bdd import scenarios

scenarios("../../docs/bdd/time_tracking_mapping_page_xlsx_open.feature")
