"""Shared portable release contents. Projects are included only by explicit name."""

from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
APPLICATION_ICONS = ("assets/voltverk-16.png", "assets/voltverk-32.png", "assets/voltverk.ico", "assets/voltverk.svg")
GUIDE_FILES = (
    "locales/README.md", "locales/en.csv", "locales/sv.csv", "locales/da.csv", "locales/de.csv",
    "docs/signatur.md", "docs/winget.md", "docs/microsoft-store.md", "docs/Voltverk-hurtigstart.pdf",
    "docs/english.md", "docs/manufacturers.md", "docs/bilder/voltverk.jpg",
    "docs/bilder/first-launch.png", "docs/bilder/forste-oppstart.png",
    "docs/bilder/symbolbibliotek.png", "docs/bilder/lysbuevisning.png", "docs/bilder/dc-nett.png",
    "docs/bilder/rapport.png", "docs/bilder/abb-epd.png", "docs/bilder/phoenix-cbm.png", "docs/bilder/enlinjeskjema.png",
    "docs/dc-nett.md", "docs/copilot.md", "docs/rapportgrunnlag.md", "docs/dc-nett.png", "docs/rapport.png",
    "docs/abb-epd24-innstillinger.md", "docs/phoenix-innstillinger.md", "docs/innstillingsdekning.md",
    "docs/vernbibliotek.md", "docs/vernformater.md", "docs/elektroniske-vern.md", "docs/iec-referanser.md",
    "docs/iec-c16.png", "docs/iec-gg16.png", "docs/nye-vern.md", "docs/ovelser.md",
    "docs/abb-epd.png", "docs/phoenix-cbm.png",
    "docs/symbolbibliotek.png", "docs/motorstarter.md", "docs/motorstarter.png",
    "docs/verndekning.md", "docs/kurveavlesning.md", "docs/kravdekning.md",
    "docs/lysbuegrunnlag.md", "docs/lysbuevisning.png", "docs/lysbue-konstruksjonsdata.png",
    "docs/fordeling.png", "docs/kabel-iz.md", "docs/lysbue-verndekning.md", "docs/lysbue-verndekning.csv",
    "docs/lysbue-verndekning-690V.csv", "docs/total-brytetid-kilder.md",
    "docs/febdok-referanse.md", "docs/kabelmeny.png", "qa/README.md", "qa/coverage.toml", "qa/run.py",
    ".codex/agents/voltverk_drawing.toml", ".codex/agents/voltverk_stress.toml",
    ".codex/agents/voltverk_standards.toml", ".codex/agents/voltverk_mapper.toml",
    ".codex/agents/voltverk_repair.toml", ".codex/agents/voltverk_verify.toml",
    "qa/arc_flash_reference.py", "qa/inventory.py", "qa/stress_sweep.py", "qa/fault_sweep.py", "qa/dc_sweep.py", "qa/kampanje.md",
    "qa/testomraader.toml", "qa/funn.md",
    "docs/vernkoordinering.png", "docs/vernvalg.png", "docs/automatsikring-C16.png", "docs/kabelvern-C16-avvik.png", "docs/nsx630n.png",
)
PUBLIC_PROJECTS = (
    "examples/Elektroniske-vern-24V.voltverk",
    "examples/Motortavle.voltverk",
    "examples/AB-fordeling.voltverk", "examples/Selektivitet.voltverk",
    "examples/Automatsikring-C16.voltverk", "examples/NSX630N.voltverk",
    "examples/Offshore-og-boligkvarter.voltverk",
    "examples/Lysbuestudie-690V.voltverk", "examples/Febdok-referanse-230V-IT.voltverk", "examples/Lysbuestudie-8-cal.voltverk",
)
PUBLIC_TESTS = (
    "tests/test_first_run.py", "tests/test_localization.py", "tests/test_localized_dialogs.py",
    "tests/test_arc_workspace.py", "tests/test_ribbon_icons.py", "tests/test_copilot_setup.py",
    "tests/test_dc_network.py", "tests/test_report_basis.py",
    "tests/test_curve_steps.py", "tests/test_curve_rescale.py", "tests/test_curve_continuation.py",
    "tests/test_vern_settings.py", "tests/test_vern_settings_ui.py", "tests/test_eaton_settings.py",
    "tests/test_channel_plot.py",
    "tests/test_vern_etim.py", "tests/test_vern_updates.py", "tests/test_additional_profiles.py",
    "tests/test_electronic_devices.py", "tests/test_iec_references.py",
    "tests/test_app_settings.py", "tests/test_editor_connections.py", "tests/test_form_suggestions.py",
    "tests/test_free_drawing.py", "tests/test_function_glyphs.py", "tests/test_motor_starter.py",
    "tests/test_ribbon.py",
    "tests/test_arc_flash_transitions.py", "tests/test_arc_flash_calc.py", "tests/test_arc_flash.py",
    "tests/test_arc_flash_ui.py", "tests/test_arc_open_air_ui.py", "tests/test_arc_flash_example.py",
    "tests/test_engine.py", "tests/test_arc_flash_catalog.py", "tests/test_manufacturer_clearing.py",
    "tests/test_board_overview.py", "tests/test_component_forms.py",
    "tests/test_abb_s202.py", "tests/test_abb_s200m.py",
    "tests/test_schneider_ic60_2p.py",
    "tests/test_industrial_catalog.py",
    "tests/test_protection_sources.py",
    "tests/test_schneider_ic60h.py",
    "tests/test_siemens_5sl6_4p.py",
    "tests/test_supplied_catalog.py",
    "tests/test_dc_endpoint.py",
    "tests/test_endpoint_cable.py",
    "tests/test_endpoint_protection.py",
    "tests/test_fault_trip_evidence.py",
    "tests/test_ac_fault.py",
    "tests/test_special_checks.py",
    "tests/test_cable_screening.py",
    "tests/test_cable_table.py", "tests/test_cable_method_e.py",
    "tests/test_cable_editor_ui.py", "tests/test_cable_overview.py",
    "tests/test_circuit_editor.py",
    "tests/test_circuit_fields.py",
    "tests/test_coupled_sources.py",
    "tests/test_pc_workflow.py",
    "tests/test_protection_picker.py",
    "tests/test_diagram_symbols.py",
    "tests/test_text_layout.py",
    "tests/test_project_sessions.py",
    "tests/test_report_schedule.py",
    "tests/test_spreadsheet.py",
    "tests/test_mcp_revisions.py",
    "tests/test_ups_operation.py",
    "tests/test_upstream_course.py",
    "tests/test_coordination_exports.py",
    "tests/test_coordination_tables.py",
    "tests/test_coordination_ui.py",
    "tests/test_conductor_curve.py",
    "tests/test_thermal_withstand.py",
    "tests/test_mcb_characteristic.py",
    "tests/test_manufacturer_curves.py",
    "tests/test_nsx630.py",
    "tests/test_protection_characteristics.py",
    "tests/test_protection_curves.py",
    "tests/test_protection_study.py",
    "tests/test_selectivity_example.py",
    "tests/test_standard_scope_acceptance.py",
    "tests/test_febdok_reference.py",
    "tests/test_febdok_reader.py", "tests/test_febdok_equipment.py",
    "tests/test_febdok_network.py", "tests/test_febdok_import_ui.py", "tests/test_febdok_workflow.py",
    "tests/test_installation_workflows.py",
    "tests/test_spare_feeder.py",
    "tests/test_shock_protection.py",
    "tests/test_norm_stress.py",
)


def app_files(root=ROOT):
    paths = sorted(root.glob("*.py"))
    paths += [
        root / name
        for name in (
            "Brukerveiledning.md",
            "README.md", "CONTRIBUTING.md", "THIRD_PARTY.md", "LICENSE",
            "Faggrunnlag.html",
            "cable_catalog_data.csv",
            "fonts/DejaVuSans.ttf",
            "fonts/DejaVuSans-Bold.ttf",
            "fonts/LICENSE.txt",
            *APPLICATION_ICONS,
            *GUIDE_FILES,
            *PUBLIC_PROJECTS,
            *PUBLIC_TESTS,
        )
    ]
    for path in paths:
        data = path.read_bytes()
        if path.name == "Faggrunnlag.html":
            start, end = (
                b"<!-- private-project:begin -->",
                b"<!-- private-project:end -->",
            )
            if data.count(start) != data.count(end):
                raise ValueError("Unbalanced private-project markers")
            data = re.sub(
                re.escape(start) + b".*?" + re.escape(end), b"", data, flags=re.S
            )
        yield path.relative_to(root).as_posix(), data
