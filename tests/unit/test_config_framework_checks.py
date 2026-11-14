"""Security heuristics inspect configuration without executing its content."""
import json

import pytest

from src.tools.analysis.config.config_analyzer import ConfigurationAnalyzer


@pytest.mark.parametrize("configuration", [
    {"DEBUG": False, "ALLOWED_HOSTS": ["example.com"], "SECRET_KEY": "${DJANGO_SECRET}"},
    {"database": {"password": "${DB_PASSWORD}"}, "ssl_verify": True},
    {"env": [{"name": "DB_PASSWORD", "valueFrom": {"secretKeyRef": {"name": "db", "key": "password"}}}]},
    {"Statement": [{"Effect": "Deny", "Action": "*", "Resource": "*"}]},
])
def test_safe_references_and_restrictive_settings(configuration, tmp_path):
    source = tmp_path / "config.json"
    source.write_text(json.dumps(configuration))
    result = ConfigurationAnalyzer().analyze_file(str(source))
    assert result.is_valid
    assert not [issue for issue in result.issues if issue.category == "security"]


def test_reports_do_not_contain_secret_values(tmp_path):
    source = tmp_path / "settings.json"
    secret = "very-private-credential-value"
    source.write_text(json.dumps({"database": {"password": secret}}))
    analyzer = ConfigurationAnalyzer()
    result = analyzer.analyze_file(str(source))
    assert any(issue.category == "security" for issue in result.issues)
    assert secret not in analyzer.generate_report([result], "json")


@pytest.mark.parametrize("content, valid", [
    ('server { error_log "/tmp/a;{b}.log" warn; }', True),
    ('server { listen 80; # ignored }\n}', True),
    ('server { listen 80;', False),
    ('server { listen 80 }', False),
])
def test_nginx_directive_boundaries(content, valid):
    assert (ConfigurationAnalyzer._parse_nginx(content) is not None) is valid
