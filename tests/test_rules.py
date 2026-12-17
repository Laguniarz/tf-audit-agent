from tfaudit.rules import decide


def test_plain_change_is_ready():
    d = decide([{"address": "aws_instance.app", "action": "update"}], [])
    assert d.status == "ready" and not d.needs_human


def test_security_group_needs_review_but_goes_to_pr():
    d = decide([{"address": "aws_security_group.app", "action": "update"}], [])
    assert d.status == "ready" and d.needs_human


def test_iam_inside_module_needs_review():
    d = decide([{"address": "module.core.aws_iam_user_policy.x", "action": "update"}], [])
    assert d.needs_human


def test_replacing_database_is_escalated():
    d = decide([{"address": "aws_db_instance.app", "action": "replace"}], ["aws_db_instance.app"])
    assert d.status == "escalated" and "aws_db_instance.app" in d.reason_pl


def test_destroying_volume_is_escalated():
    d = decide([], ["aws_ebs_volume.old_reports"])
    assert d.status == "escalated"


def test_destroying_stateless_resource_needs_human_only():
    d = decide([], ["aws_instance.tmp"])
    assert d.status == "ready" and d.needs_human
