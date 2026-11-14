"""Unit tests for the OUI vendor database and WiFi channel map.

Target: ``src.tools.network.network_connectivity_complex.tools.wifi_analyzer``.
"""

from src.tools.network.network_connectivity_complex.tools.wifi_analyzer import (
    ChannelBand,
    OUIDatabase,
    WiFiChannelMap,
    WiFiSecurityType,
)


class TestOUIDatabaseRealImplementation:
    """Test OUI Database real implementation - SECURITY CRITICAL."""
    
    def test_oui_database_initialization(self):
        """Test OUI database initializes with vendor mappings."""
        
        oui_db = OUIDatabase()
        
        # Verify database is populated
        assert len(oui_db.oui_map) > 100  # Should have 200+ mappings
        assert isinstance(oui_db.oui_map, dict)
    
    def test_intel_vendor_detection(self):
        """Test Intel vendor identification - Critical for enterprise networks."""
        
        oui_db = OUIDatabase()
        
        # Test known Intel MAC prefixes
        intel_macs = [
            "00:1B:21:AA:BB:CC",
            "00:13:02:DD:EE:FF", 
            "3C:A9:F4:11:22:33"
        ]
        
        for mac in intel_macs:
            vendor = oui_db.get_vendor(mac)
            assert vendor == "Intel", f"Failed to identify Intel for {mac}"
    
    def test_apple_vendor_detection(self):
        """Test Apple vendor identification - Critical for mobile device detection."""
        
        oui_db = OUIDatabase()
        
        # Test known Apple MAC prefixes
        apple_macs = [
            "00:03:93:AA:BB:CC",
            "A4:C3:61:DD:EE:FF",
            "BC:52:B7:11:22:33"
        ]
        
        for mac in apple_macs:
            vendor = oui_db.get_vendor(mac)
            assert vendor == "Apple", f"Failed to identify Apple for {mac}"
    
    def test_network_vendor_detection(self):
        """Test network equipment vendor detection - Critical for network analysis."""
        
        oui_db = OUIDatabase()
        
        # Test major network equipment vendors
        network_vendors = [
            ("00:1A:A0:AA:BB:CC", "Netgear"),
            ("00:0C:41:DD:EE:FF", "Linksys"),
            ("00:07:7D:11:22:33", "D-Link"),
            ("00:1F:90:44:55:66", "ASUS")
        ]
        
        for mac, expected_vendor in network_vendors:
            vendor = oui_db.get_vendor(mac)
            assert vendor == expected_vendor, f"Failed to identify {expected_vendor} for {mac}"
    
    def test_case_insensitive_lookup(self):
        """Test case insensitive MAC address lookup."""
        
        oui_db = OUIDatabase()
        
        # Test case variations
        test_cases = [
            "00:1b:21:aa:bb:cc",  # lowercase
            "00:1B:21:AA:BB:CC",  # uppercase
            "00:1b:21:AA:bb:CC"   # mixed case
        ]
        
        for mac in test_cases:
            vendor = oui_db.get_vendor(mac)
            assert vendor == "Intel", f"Case sensitivity issue with {mac}"
    
    def test_invalid_mac_handling(self):
        """Test invalid MAC address handling."""
        
        oui_db = OUIDatabase()
        
        # Test invalid inputs
        invalid_macs = [
            "",              # Empty string
            None,            # None value
            "invalid",       # Invalid format
            "12:34",         # Too short
            "ZZ:ZZ:ZZ:AA:BB:CC"  # Invalid hex
        ]
        
        for mac in invalid_macs:
            vendor = oui_db.get_vendor(mac)
            assert vendor is None, f"Should return None for invalid MAC: {mac}"
    
    def test_unknown_vendor_handling(self):
        """Test unknown vendor handling."""
        
        oui_db = OUIDatabase()
        
        # Test unknown MAC prefixes
        unknown_macs = [
            "FF:FF:FF:AA:BB:CC",
            "99:99:99:DD:EE:FF"
        ]
        
        for mac in unknown_macs:
            vendor = oui_db.get_vendor(mac)
            assert vendor is None, f"Should return None for unknown MAC: {mac}"
    
    def test_custom_vendor_mapping(self):
        """Test adding custom vendor mappings."""
        
        oui_db = OUIDatabase()
        
        # Add custom vendor
        oui_db.add_vendor_mapping("00:11:22", "TestVendor")
        
        # Verify custom vendor is found
        vendor = oui_db.get_vendor("00:11:22:AA:BB:CC")
        assert vendor == "TestVendor"
        
        # Test case insensitive custom mapping
        vendor2 = oui_db.get_vendor("00:11:22:dd:ee:ff")
        assert vendor2 == "TestVendor"


class TestWiFiChannelMapRealImplementation:
    """Test WiFi Channel Map real implementation - CORE NETWORK FEATURE."""
    
    def test_2_4ghz_channel_frequencies(self):
        """Test 2.4GHz channel to frequency mapping."""
        
        # Test standard 2.4GHz channels
        expected_mappings = {
            1: 2412,
            6: 2437,
            11: 2462,
            14: 2484  # Japan only
        }
        
        for channel, expected_freq in expected_mappings.items():
            freq = WiFiChannelMap.get_frequency(channel)
            assert freq == expected_freq, f"Channel {channel} should be {expected_freq} MHz"
    
    def test_5ghz_channel_frequencies(self):
        """Test 5GHz channel to frequency mapping."""
        
        # Test common 5GHz channels
        expected_mappings = {
            36: 5180,
            149: 5745,
            165: 5825
        }
        
        for channel, expected_freq in expected_mappings.items():
            freq = WiFiChannelMap.get_frequency(channel)
            assert freq == expected_freq, f"Channel {channel} should be {expected_freq} MHz"
    
    def test_band_identification(self):
        """Test frequency band identification."""
        
        # Test band identification
        band_tests = [
            (1, ChannelBand.BAND_2_4GHZ),
            (6, ChannelBand.BAND_2_4GHZ),
            (36, ChannelBand.BAND_5GHZ),
            (149, ChannelBand.BAND_5GHZ)
        ]
        
        for channel, expected_band in band_tests:
            band = WiFiChannelMap.get_band(channel)
            assert band == expected_band, f"Channel {channel} should be {expected_band.value}"
    
    def test_non_overlapping_channels(self):
        """Test non-overlapping channel identification."""
        
        # Test 2.4GHz non-overlapping channels
        non_overlapping_2_4 = WiFiChannelMap.get_non_overlapping_channels(ChannelBand.BAND_2_4GHZ)
        assert non_overlapping_2_4 == [1, 6, 11]
        
        # Test 5GHz channels (should be many non-overlapping)
        non_overlapping_5 = WiFiChannelMap.get_non_overlapping_channels(ChannelBand.BAND_5GHZ)
        assert len(non_overlapping_5) > 20  # Many non-overlapping 5GHz channels


class TestSecurityEnums:
    """Test security-related enums."""
    
    def test_wifi_security_types(self):
        """Test WiFi security type enum values."""
        
        # Test critical security types
        assert WiFiSecurityType.OPEN.value == "Open"
        assert WiFiSecurityType.WEP.value == "WEP"
        assert WiFiSecurityType.WPA2.value == "WPA2"
        assert WiFiSecurityType.WPA3.value == "WPA3"
        assert WiFiSecurityType.ENTERPRISE.value == "Enterprise"
