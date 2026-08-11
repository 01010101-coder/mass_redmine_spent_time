pytest_plugins = [
    "tests.bdd.steps.time_tracking_mapping_page_steps",
    "tests.bdd.steps.time_tracking_mapping_page_mapping_tasks_steps",
]

from pytest_bdd import scenarios

scenarios("../../docs/bdd/time_tracking_mapping_page_mapping_tasks.feature")
