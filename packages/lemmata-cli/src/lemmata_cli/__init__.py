"""Unified CLI package (`lemmata-cli`) for Lemmata."""

from lemmata_cli.client_config import (
    ClientRegistrationResult,
    detect_installed_clients,
    register_mcp_client,
    register_mcp_clients,
)
from lemmata_cli.doctor import DoctorCheck, parse_ssh_config_aliases, run_doctor
from lemmata_cli.lifecycle import (
    LifecyclePlan,
    StackManifest,
    UnifiedStatusReport,
    VsixInstallResult,
    build_status_report,
    install_lemmata_vscode_extension,
    is_bundled_wheel_install,
    load_stack_manifest,
    run_lifecycle,
)
from lemmata_cli.main import app, build_h5serve_command
from lemmata_cli.plugins_installer import (
    InstalledPluginRecord,
    find_symlinks,
    install_acpira_plugins,
    install_antigravity_plugin,
    validate_plugin_manifest,
)
from lemmata_cli.scaffolder import ScaffoldResult, init_physics_project, init_publish_layer

__all__ = [
    "ClientRegistrationResult",
    "DoctorCheck",
    "InstalledPluginRecord",
    "LifecyclePlan",
    "ScaffoldResult",
    "StackManifest",
    "UnifiedStatusReport",
    "VsixInstallResult",
    "app",
    "build_h5serve_command",
    "build_status_report",
    "detect_installed_clients",
    "find_symlinks",
    "init_physics_project",
    "init_publish_layer",
    "install_acpira_plugins",
    "install_antigravity_plugin",
    "install_lemmata_vscode_extension",
    "is_bundled_wheel_install",
    "load_stack_manifest",
    "parse_ssh_config_aliases",
    "register_mcp_client",
    "register_mcp_clients",
    "run_doctor",
    "run_lifecycle",
    "validate_plugin_manifest",
]
