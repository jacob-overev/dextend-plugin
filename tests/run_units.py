#!/usr/bin/env python3
# Dextend | Developed by Overev
"""Run mandatory host cases and report parameterized examples separately."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parent


class UnitResult(unittest.TextTestResult):
    examples = 0

    def addSubTest(self, test, subtest, err):
        self.examples += 1
        super().addSubTest(test, subtest, err)


def main():
    loader = unittest.defaultTestLoader
    suite = loader.discover(str(ROOT / "unit"))
    suite.addTests(loader.loadTestsFromNames([
        "test_updater.ManifestTests",
        "test_phone_policy.PolicyTests",
        "test_priority_cycle.PriorityCycle",
        "test_receiver_native.ConfigTests",
        "test_package_licenses.LicensePackagingTests",
        "test_diagnostics.DiagnosticsTests",
        "test_diagnostics.NativeBootTests.test_factory_timeout_leaves_oem_running_and_returns_retry_code",
        "test_service.KeyRollbackTests",
        "test_service.ServiceTests.test_diagnostics_without_card_and_with_origin_guard",
        "test_service.ServiceTests.test_csrf_rejected",
        "test_service.ServiceTests.test_keys_preserve_existing_and_do_not_duplicate_restricted_key",
        "test_service.ServiceTests.test_keys_reject_symlink_and_private_key",
        "test_service.ServiceTests.test_ssh_requires_opt_in_and_valid_local_key",
        "test_service.ServiceTests.test_no_card",
        "test_service.ServiceTests.test_external_identity_and_replug_ignore_interface_name",
        "test_service.ServiceTests.test_internal_radio_never_selected",
        "test_service.ServiceTests.test_oem_barrier_requires_sdio_not_usb_wlan0",
        "test_service.ServiceTests.test_absent_card_rejects_network_writes",
        "test_usb_packages.ReleaseSequenceTests",
        "test_usb_packages.EnvelopeTests",
        "test_usb_packages.RuntimeBudgetTests",
        "test_usb_packages.RadioConfigTests",
        # Production installer with synthetic fingerprints, storage and payloads.
        "test_usb_packages.TransactionTests.test_radio_corrupt_baseline_rejects_without_writes",
        "test_usb_packages.TransactionTests.test_network_preflight_rejects_without_writes",
        "test_usb_packages.TransactionTests.test_reject_wrong_product",
        "test_usb_packages.TransactionTests.test_reject_readonly_usb",
        "test_usb_packages.TransactionTests.test_reject_foreign_hook",
        "test_usb_packages.TransactionTests.test_report_symlink_is_not_followed",
        "test_usb_packages.TransactionTests.test_bundle_damage_stops_before_transaction",
        "test_usb_packages.TransactionTests.test_update_does_not_remove_old_release_below_restore_reserve",
        "test_usb_packages.TransactionTests.test_first_boot_failure_falls_back_to_oem",
        "test_usb_packages.TransactionTests.test_interrupted_attempt_rolls_back_without_running_candidate",
        "test_usb_packages.TransactionTests.test_restore_preserves_unrelated_file",
        "test_usb_packages.TransactionTests.test_restore_refuses_unknown_managed_file",
        "test_usb_packages.TransactionTests.test_unknown_rcs_is_never_replaced",
        "test_usb_packages.TransactionTests.test_beta15_hook_requires_its_matching_boot_controller_for_upgrade",
        "test_usb_packages.TransactionTests.test_diagnostic_drive_guard_follows_media_and_preserves_existing_owner",
        "test_usb_packages.TransactionTests.test_restore_preserves_foreign_usb_guard",
        "test_usb_packages.TransactionTests.test_repeat_same_image_does_not_rewrite_flash",
        "test_usb_packages.TransactionTests.test_update_requires_confirmed_boot",
        "test_usb_packages.TransactionTests.test_reject_downgrade_after_confirmation",
        "test_usb_packages.TransactionTests.test_reject_low_flash",
        "test_usb_packages.TransactionTests.test_failed_removal_never_writes_new_release",
        "test_usb_packages.TransactionTests.test_interrupted_remove_can_resume",
        "test_usb_packages.TransactionTests.test_radio_interrupted_write_keeps_baseline_for_restore",
        "test_usb_packages.TransactionTests.test_web_restore_keeps_oem_settings_and_reports_after_request",
        "test_usb_packages.TransactionTests.test_network_update_without_usb_preserves_oem",
    ]))
    result = unittest.TextTestRunner(verbosity=2, resultclass=UnitResult).run(suite)
    print(f"Python: {result.testsRun} test methods, {result.examples} parameterized examples, "
          f"{len(result.skipped)} skipped.", flush=True)
    return 0 if result.wasSuccessful() and not result.skipped else 1


if __name__ == "__main__":
    sys.exit(main())
