import unittest
import os
import json
from tests.test_utils import TestUtils
from config_manager import ConfigManager

class TestConfig:
    """Configuration management for test suite"""
    
    _default_config = {
        'temp_dir': None,  # Will be set at runtime
        'gui': {
            'enabled': True,
            'screenshot_dir': 'test-reports/screenshots',
            'wait_time': 0.5  # seconds to wait for GUI operations
        },
        'file_sizes': {
            'small': 1024,        # 1 KB
            'medium': 1024*1024,  # 1 MB
            'large': 1024*1024*10 # 10 MB
        },
        'timeouts': {
            'short': 5,   # 5 seconds
            'medium': 30, # 30 seconds
            'long': 120   # 2 minutes
        },
        'parallel': {
            'enabled': True,
            'max_workers': None  # Will use CPU count if None
        }
    }
    
    @classmethod
    def load(cls):
        """Load test configuration, combining defaults with custom settings"""
        # Start with default config
        config = cls._default_config.copy()
        
        # Look for custom config file
        config_file = os.getenv('RFU_TEST_CONFIG', 'test_config.json')
        if os.path.exists(config_file):
            with open(config_file, 'r') as f:
                custom_config = json.load(f)
                cls._update_recursive(config, custom_config)
        
        # Apply environment variables
        cls._apply_env_vars(config)
        
        # Set runtime values
        config['temp_dir'] = os.getenv('RFU_TEST_TEMP_DIR') or os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            'test-tmp'
        )
        
        # Create required directories
        os.makedirs(config['temp_dir'], exist_ok=True)
        os.makedirs(config['gui']['screenshot_dir'], exist_ok=True)
        
        return config
    
    @staticmethod
    def _update_recursive(base, update):
        """Recursively update a dictionary"""
        for key, value in update.items():
            if key in base and isinstance(base[key], dict):
                if isinstance(value, dict):
                    TestConfig._update_recursive(base[key], value)
                else:
                    base[key] = value
            else:
                base[key] = value
    
    @staticmethod
    def _apply_env_vars(config):
        """Apply environment variables to configuration"""
        # GUI settings
        if os.getenv('RFU_TEST_NO_GUI'):
            config['gui']['enabled'] = False
        
        # Parallel execution
        if os.getenv('RFU_TEST_NO_PARALLEL'):
            config['parallel']['enabled'] = False
        if os.getenv('RFU_TEST_MAX_WORKERS'):
            config['parallel']['max_workers'] = int(os.getenv('RFU_TEST_MAX_WORKERS'))
        
        # Timeouts
        for timeout in config['timeouts']:
            env_var = f'RFU_TEST_TIMEOUT_{timeout.upper()}'
            if os.getenv(env_var):
                config['timeouts'][timeout] = int(os.getenv(env_var))
    
    @staticmethod
    def save_current():
        """Save current configuration to file"""
        config = TestConfig.load()
        with open('test_config.json', 'w') as f:
            json.dump(config, f, indent=4)