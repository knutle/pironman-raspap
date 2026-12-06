from utils import log
import os
import re
import subprocess
import shutil
import psutil


def get_system_uptime():
    with open('/proc/uptime', 'r', encoding='ascii') as uptime_file:
        return float(uptime_file.readline().split()[0])


def get_cpu_temperature():
    '''
    Return CPU temperature as a character string
    '''
    return psutil.sensors_temperatures()['cpu_thermal'][0].current


def get_ram_info():
    '''
    Return RAM information (unit=kb) in a list
    Index 0: total RAM
    Index 1: used RAM
    Index 2: free RAM
    '''
    memory_info = psutil.virtual_memory()
    memory = {
        'total': memory_info.total / 1024 / 1024 / 1024,
        'percent': memory_info.percent,
        'used': memory_info.used / 1024 / 1024 / 1024,
    }
    return memory

def get_cpu_usage():
    '''
    Return % of CPU used as a character string
    '''
    return psutil.cpu_percent()

def get_disk_info():
    total, used, free = shutil.disk_usage("/")
    disk = {
        'total': round(total / (2**30), 2),
        'used': round(used / (2**30), 2),
        'free': round(free / (2**30), 2),
        'percent': round(used/ total * 100, 2),
    }
    return(disk)

# IP address
def getIP():
    IPs = {}
    NIC_devices = []
    NIC_devices = os.listdir('/sys/class/net/')
    # print(NIC_devices)

    for NIC in NIC_devices:
        if NIC == 'lo':
            continue
        try:
            IPs[NIC] = subprocess.check_output('ifconfig ' + NIC + ' | grep "inet " | awk \'{print $2}\'', shell=True).decode().strip('\n')
        except:
            continue
        # print(NIC, IPs[NIC])

    return IPs

def getMAC():
    MACs = {}
    NIC_devices = []
    NIC_devices = os.listdir('/sys/class/net/')
    # print(NIC_devices)
    for NIC in NIC_devices:
        if NIC == 'lo':
            continue
        try:
            with open('/sys/class/net/' + NIC + '/address', 'r') as f:
                MACs[NIC] = f.readline().strip()
        except:
            continue
        # print(NIC, MACs[NIC])

    return MACs


HOSTAPD_CONF = '/etc/hostapd/hostapd.conf'
_AP_COMMAND_ENV = {'PATH': '/usr/sbin:/usr/bin:/sbin:/bin', 'LC_ALL': 'C'}


def _read_hostapd_config():
    config = {}
    try:
        with open(HOSTAPD_CONF, 'r', encoding='utf-8') as config_file:
            for line in config_file:
                line = line.strip()
                if not line or line.startswith('#') or '=' not in line:
                    continue
                key, value = line.split('=', 1)
                config[key.strip()] = value.strip()
    except OSError:
        pass
    return config


def get_ap_interface():
    return _read_hostapd_config().get('interface') or 'wlan0'


_last_ap_ip_error = None


def get_ap_ip(interface=None):
    global _last_ap_ip_error

    interface = interface or get_ap_interface()
    try:
        result = subprocess.run(
            ['ip', '-4', '-o', 'addr', 'show', 'dev', interface],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
            env=_AP_COMMAND_ENV,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        message = f'ip address query failed for {interface}: {error}'
        if message != _last_ap_ip_error:
            log(message)
        _last_ap_ip_error = message
        return None

    if result.returncode != 0:
        output = '; '.join(
            value.strip() for value in (result.stdout, result.stderr) if value
        )
        message = (
            f'ip address query failed for {interface} '
            f'(exit {result.returncode}): {output}'
        )
        if message != _last_ap_ip_error:
            log(message)
        _last_ap_ip_error = message
        return None

    _last_ap_ip_error = None
    match = re.search(r'\binet (\d+\.\d+\.\d+\.\d+)', result.stdout)
    return match.group(1) if match else None


_last_ap_clients_error = None


def get_connected_ap_clients(interface=None):
    global _last_ap_clients_error

    interface = interface or get_ap_interface()
    try:
        result = subprocess.run(
            ['iw', 'dev', interface, 'station', 'dump'],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
            env=_AP_COMMAND_ENV,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        message = f'iw station query failed for {interface}: {error}'
        if message != _last_ap_clients_error:
            log(message)
        _last_ap_clients_error = message
        return None

    if result.returncode != 0:
        output = '; '.join(
            value.strip() for value in (result.stdout, result.stderr) if value
        )
        message = (
            f'iw station query failed for {interface} '
            f'(exit {result.returncode}): {output}'
        )
        if message != _last_ap_clients_error:
            log(message)
        _last_ap_clients_error = message
        return None

    stations = re.findall(
        r'^Station ((?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2})\b',
        result.stdout,
        re.MULTILINE,
    )
    has_station_lines = any(
        line.startswith('Station ') for line in result.stdout.splitlines()
    )
    if has_station_lines and not stations:
        message = (
            f'iw station query returned invalid output for {interface}: '
            f'{result.stdout.strip()}'
        )
        if message != _last_ap_clients_error:
            log(message)
        _last_ap_clients_error = message
        return None

    _last_ap_clients_error = None
    return len(stations)


_last_ap_ssid_error = None


def get_ap_ssid(interface=None):
    global _last_ap_ssid_error

    config = _read_hostapd_config()
    ssid = config.get('ssid')
    if ssid:
        _last_ap_ssid_error = None
        return ssid

    interface = interface or config.get('interface') or 'wlan0'
    try:
        result = subprocess.run(
            ['iw', 'dev', interface, 'info'],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
            env=_AP_COMMAND_ENV,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        message = f'iw SSID query failed for {interface}: {error}'
        if message != _last_ap_ssid_error:
            log(message)
        _last_ap_ssid_error = message
        return None

    if result.returncode != 0:
        output = '; '.join(
            value.strip() for value in (result.stdout, result.stderr) if value
        )
        message = (
            f'iw SSID query failed for {interface} '
            f'(exit {result.returncode}): {output}'
        )
        if message != _last_ap_ssid_error:
            log(message)
        _last_ap_ssid_error = message
        return None

    match = re.search(r'^\s*ssid (.+)$', result.stdout, re.MULTILINE)
    if match:
        _last_ap_ssid_error = None
        return match.group(1).strip() or None

    message = f'iw SSID query returned no SSID for {interface}'
    if message != _last_ap_ssid_error:
        log(message)
    _last_ap_ssid_error = message
    return None



if __name__ == '__main__':
    # CPU informatiom
    cpu_temp = get_cpu_temperature()
    cpu_usage = get_cpu_usage()
    # RAM information
    # Output is in kb, here I convert it in Mb for readability
    ram_info = get_ram_info()
    ram_total = ram_info['total']
    ram_used = ram_info['used']
    ram_percent = ram_info['percent']
    # Disk information
    disk_info = get_disk_info()
    disk_total = disk_info['total']
    disk_used = disk_info['used']
    disk_percent = disk_info['percent']
    # IP
    IPs = getIP()
    wlan0 = None
    eth0 = None
    if 'wlan0' in IPs and IPs['wlan0'] != None and IPs['wlan0'] != '':
        wlan0 = IPs['wlan0']
    if 'eth0' in IPs and IPs['eth0'] != None and IPs['eth0'] != '':
        eth0 = IPs['eth0']

    print(f'CPU Temperature = {cpu_temp} \'C')
    print(f'CPU Use = {cpu_usage} %')
    print('')
    print(f'RAM Total = {ram_total} GB')
    print(f'RAM Used = {ram_used} GB')
    print(f'RAM Usage = {ram_percent} %')
    print('')
    print(f'DISK Total Space = {disk_total} GB')
    print(f'DISK Used Space = {disk_used} GB')
    print(f'DISK Used Percentage = {disk_percent} %')
    print('')
    print('wlan0 : %s'%wlan0)
    print('eth0 : %s'%eth0)
    print('')



