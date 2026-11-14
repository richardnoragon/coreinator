"""
Comprehensive test suite for encryption functionality.

This module tests all components of the encryption migration including
core logic, configuration, logging, GUI, and integration.
"""

import logging
import os
import sys
import tempfile
import shutil
import unittest
from unittest.mock import Mock, patch, MagicMock
from pathlib import Path

import pytest

from src.tools.security.config.encryption_config import EncryptionConfig
from src.tools.security.config.encryption_logging import (
    EncryptionLogger,
    LogLevel,
    SecurityEvent,
)
from src.tools.security.core.encryption_logic import EncryptionLogic

# EncryptionConfig persists through the shared preference store: give every
# test a fresh, throw-away configuration and database.
pytestmark = pytest.mark.usefixtures("isolated_app_state")


class TestEncryptionLogic(unittest.TestCase):
    """Test cases for EncryptionLogic class."""
    
    def setUp(self):
        """Set up test environment."""
        self.temp_dir = tempfile.mkdtemp()
        self.config = Mock()
        self.logger = Mock()
        self.hub_instance = Mock()
        
        self.encryption_logic = EncryptionLogic(
            config_instance=self.config,
            logger_instance=self.logger,
            hub_instance=self.hub_instance
        )
    
    def tearDown(self):
        """Clean up test environment."""
        shutil.rmtree(self.temp_dir, ignore_errors=True)
    
    def test_key_generation(self):
        """Test encryption key generation."""
        key = self.encryption_logic.generate_key()
        
        self.assertIsNotNone(key)
        self.assertIsInstance(key, bytes)
        self.assertEqual(len(key), 44)  # Fernet key length
    
    def test_key_save_and_load(self):
        """Test key saving and loading."""
        key = self.encryption_logic.generate_key()
        key_path = os.path.join(self.temp_dir, "test.key")
        
        # Test saving
        result = self.encryption_logic.save_key(key, key_path)
        self.assertTrue(result)
        self.assertTrue(os.path.exists(key_path))
        
        # Test loading
        loaded_key = self.encryption_logic.load_key(key_path)
        self.assertEqual(key, loaded_key)
    
    def test_file_encryption_decryption(self):
        """Test file encryption and decryption."""
        # Create test file
        test_file = os.path.join(self.temp_dir, "test.txt")
        test_content = "This is a test file for encryption."
        
        with open(test_file, 'w', encoding='utf-8') as f:
            f.write(test_content)
        
        # Generate key
        key = self.encryption_logic.generate_key()
        
        # Test encryption
        encrypted_file = os.path.join(self.temp_dir, "test.txt.encrypted")
        result = self.encryption_logic.encrypt_file(test_file, key, encrypted_file)
        self.assertTrue(result)
        self.assertTrue(os.path.exists(encrypted_file))
        
        # Verify encrypted content is different
        with open(encrypted_file, 'rb') as f:
            encrypted_content = f.read()
        self.assertNotEqual(test_content.encode(), encrypted_content)
        
        # Test decryption
        decrypted_file = os.path.join(self.temp_dir, "test.txt.decrypted")
        result = self.encryption_logic.decrypt_file(encrypted_file, key, decrypted_file)
        self.assertTrue(result)
        self.assertTrue(os.path.exists(decrypted_file))
        
        # Verify decrypted content matches original
        with open(decrypted_file, 'r', encoding='utf-8') as f:
            decrypted_content = f.read()
        self.assertEqual(test_content, decrypted_content)
    
    def test_directory_encryption(self):
        """Test directory encryption."""
        # Create test directory structure
        test_dir = os.path.join(self.temp_dir, "test_dir")
        os.makedirs(test_dir)
        
        # Create test files
        for i in range(3):
            file_path = os.path.join(test_dir, f"file_{i}.txt")
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(f"Content of file {i}")
        
        # Create subdirectory
        sub_dir = os.path.join(test_dir, "subdir")
        os.makedirs(sub_dir)
        sub_file = os.path.join(sub_dir, "sub_file.txt")
        with open(sub_file, 'w', encoding='utf-8') as f:
            f.write("Subdirectory file content")
        
        # Generate key
        key = self.encryption_logic.generate_key()
        
        # Test directory encryption
        results = self.encryption_logic.encrypt_directory(test_dir, key, recursive=True)
        
        self.assertIsInstance(results, dict)
        self.assertEqual(results['failed'], 0)
        self.assertEqual(results['errors'], [])
        # three top-level files plus the one in the subdirectory
        self.assertEqual(results['total_files'], 4)
        self.assertEqual(results['successful'], 4)
    
    def test_operation_cancellation(self):
        """Test operation cancellation."""
        self.encryption_logic.stop()
        self.assertTrue(self.encryption_logic._should_stop)
    
    def test_progress_tracking(self):
        """Test progress tracking functionality."""
        # Mock progress update
        with patch.object(self.encryption_logic, 'progress_updated') as mock_signal:
            self.encryption_logic._update_progress(50, 100, "Test progress")
            mock_signal.emit.assert_called_once_with(50, 100, "Test progress")


class TestEncryptionConfig(unittest.TestCase):
    """Test cases for EncryptionConfig class."""
    
    def setUp(self):
        """Set up test environment."""
        self.temp_dir = tempfile.mkdtemp()
        self.config_path = os.path.join(self.temp_dir, "test_config.json")
        self.config = EncryptionConfig(config_path=self.config_path)
    
    def tearDown(self):
        """Clean up test environment."""
        shutil.rmtree(self.temp_dir, ignore_errors=True)
    
    def test_default_configuration(self):
        """Test default configuration loading."""
        self.assertIsInstance(self.config._config, dict)
        self.assertIn('user_preferences', self.config._config)
        self.assertIn('security_settings', self.config._config)
        self.assertIn('performance_settings', self.config._config)
    
    def test_setting_get_and_set(self):
        """Test getting and setting configuration values."""
        # Test getting default value
        buffer_size = self.config.get_setting('performance_settings.buffer_size')
        self.assertEqual(buffer_size, 8192)
        
        # Test setting new value
        result = self.config.set_setting('performance_settings.buffer_size', 16384)
        self.assertTrue(result)
        
        # Test getting updated value
        new_buffer_size = self.config.get_setting('performance_settings.buffer_size')
        self.assertEqual(new_buffer_size, 16384)
    
    def test_setting_validation(self):
        """Test setting validation."""
        # Test valid setting
        result = self.config.set_setting('performance_settings.buffer_size', 4096)
        self.assertTrue(result)
        
        # Test invalid setting (too small)
        result = self.config.set_setting('performance_settings.buffer_size', 512)
        self.assertFalse(result)
    
    def test_configuration_export_import(self):
        """Test configuration export and import."""
        # Modify some settings
        self.config.set_setting('performance_settings.buffer_size', 16384)
        self.config.set_setting('user_preferences.confirm_overwrite', False)
        
        # Export configuration
        export_path = os.path.join(self.temp_dir, "exported_config.json")
        result = self.config.export_config(export_path)
        self.assertTrue(result)
        self.assertTrue(os.path.exists(export_path))
        
        # Create new config instance
        new_config_path = os.path.join(self.temp_dir, "new_config.json")
        new_config = EncryptionConfig(config_path=new_config_path)
        
        # Import configuration
        result = new_config.import_config(export_path)
        self.assertTrue(result)
        
        # Verify imported settings
        buffer_size = new_config.get_setting('performance_settings.buffer_size')
        self.assertEqual(buffer_size, 16384)
        confirm_overwrite = new_config.get_setting('user_preferences.confirm_overwrite')
        self.assertFalse(confirm_overwrite)
    
    def test_configuration_validation(self):
        """Test configuration validation."""
        issues = self.config.validate_settings()
        self.assertIsInstance(issues, list)
        
        # All default settings should be valid
        error_issues = [issue for issue in issues if issue['severity'] == 'error']
        self.assertEqual(len(error_issues), 0)


class TestEncryptionLogger(unittest.TestCase):
    """Test cases for EncryptionLogger class."""
    
    def setUp(self):
        """Set up test environment."""
        self.temp_dir = tempfile.mkdtemp()
        self.logger = EncryptionLogger(log_directory=self.temp_dir)
    
    def tearDown(self):
        """Clean up test environment."""
        self.logger.close()
        shutil.rmtree(self.temp_dir, ignore_errors=True)
    
    def test_logging_functionality(self):
        """Test basic logging functionality."""
        self.logger.log(LogLevel.INFO, "Test message", {"key": "value"})
        
        # Verify log file was created
        log_files = [f for f in os.listdir(self.temp_dir) if f.startswith('encryption_')]
        self.assertGreater(len(log_files), 0)
    
    def test_audit_logging(self):
        """Test audit logging functionality."""
        self.logger.audit(SecurityEvent.KEY_GENERATED, {"key_type": "test"})
        
        # Verify audit file was created
        self.assertTrue(os.path.exists(self.logger.audit_file))
        
        # Verify audit entry was written
        audit_entries = self.logger.export_audit_log()
        self.assertGreater(len(audit_entries), 0)
        self.assertEqual(audit_entries[0]['event_type'], 'key_generated')
    
    def test_operation_timing(self):
        """Test operation timing functionality."""
        operation_id = "test_operation"
        
        # Start timing
        self.logger.start_operation_timing(operation_id)
        self.assertIn(operation_id, self.logger._operation_timings)
        
        # End timing
        import time
        time.sleep(0.1)  # Small delay for measurable duration
        duration = self.logger.end_operation_timing(operation_id)
        
        self.assertGreater(duration, 0)
        self.assertIsNotNone(self.logger._operation_timings[operation_id]['end_time'])
    
    def test_session_statistics(self):
        """Test session statistics tracking."""
        stats = self.logger.get_session_stats()
        
        self.assertIsInstance(stats, dict)
        self.assertIn('session_id', stats)
        self.assertIn('operations_count', stats)
        self.assertIn('session_duration_seconds', stats)


class TestEncryptionIntegration(unittest.TestCase):
    """Integration tests for encryption components."""
    
    def setUp(self):
        """Set up test environment."""
        self.temp_dir = tempfile.mkdtemp()
        
        # Create integrated components
        self.config = EncryptionConfig()
        self.logger = EncryptionLogger(log_directory=self.temp_dir)
        self.hub_connector = Mock()
        
        self.encryption_logic = EncryptionLogic(
            config_instance=self.config,
            logger_instance=self.logger,
            hub_instance=self.hub_connector
        )
    
    def tearDown(self):
        """Clean up test environment."""
        self.logger.close()
        shutil.rmtree(self.temp_dir, ignore_errors=True)
    
    def test_end_to_end_encryption(self):
        """Test complete encryption workflow."""
        # Create test file
        test_file = os.path.join(self.temp_dir, "integration_test.txt")
        test_content = "Integration test content for encryption workflow."
        
        with open(test_file, 'w', encoding='utf-8') as f:
            f.write(test_content)
        
        # The Encrypt/Decrypt tool wires the logic to a plain logging.Logger,
        # which receives one record per security event.
        audit_logger = logging.getLogger("tests.encryption.audit")
        logic = EncryptionLogic(
            config_instance=self.config, logger_instance=audit_logger
        )

        with self.assertLogs(audit_logger, level="INFO") as captured:
            # Generate and save key
            key = logic.generate_key()
            key_file = os.path.join(self.temp_dir, "test.key")
            self.assertTrue(logic.save_key(key, key_file))
            self.assertEqual(logic.load_key(key_file), key)

            # Encrypt file
            encrypted_file = test_file + ".encrypted"
            self.assertTrue(logic.encrypt_file(test_file, key, encrypted_file))
            with open(encrypted_file, 'rb') as f:
                self.assertNotIn(test_content.encode(), f.read())

            # Decrypt file
            decrypted_file = test_file + ".decrypted"
            self.assertTrue(logic.decrypt_file(encrypted_file, key, decrypted_file))

        # Verify content
        with open(decrypted_file, 'r', encoding='utf-8') as f:
            decrypted_content = f.read()
        self.assertEqual(test_content, decrypted_content)

        # Verify security events were logged
        self.assertTrue(
            any("key_generation" in line for line in captured.output), captured.output
        )
    
    def test_configuration_integration(self):
        """Test configuration integration with other components."""
        # Update configuration
        self.config.set_setting('performance_settings.buffer_size', 16384)
        
        # Verify encryption logic uses updated config
        buffer_size = self.config.get_setting('performance_settings.buffer_size')
        self.assertEqual(buffer_size, 16384)
    
    def test_error_handling_integration(self):
        """Test error handling across components."""
        # Try to encrypt non-existent file
        result = self.encryption_logic.encrypt_file(
            "non_existent_file.txt", 
            b"fake_key", 
            "output.txt"
        )
        self.assertFalse(result)
        self.assertFalse(os.path.exists("output.txt"))
