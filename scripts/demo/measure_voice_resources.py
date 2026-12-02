"""Đo CPU/RAM toàn máy khi chạy tuần tự smoke audio, ảnh, EN trên cổng 9000."""
import json
import subprocess
import sys
from pathlib import Path

import psutil


def main():
    script = Path(__file__).with_name('smoke_voice.py')
    print(json.dumps({'baseline_ram_percent': psutil.virtual_memory().percent,
                      'baseline_cpu_percent': psutil.cpu_percent(interval=0.25)}), flush=True)
    for kind in ('audio', 'file', 'en'):
        samples = []
        with subprocess.Popen([sys.executable, '-X', 'utf8', str(script), kind]) as run:
            while run.poll() is None:
                cpu = psutil.cpu_percent(interval=0.25)
                samples.append((cpu, psutil.virtual_memory().percent))
            if run.returncode:
                raise SystemExit(run.returncode)
        print(json.dumps(dict(kind=kind, samples=len(samples),
                              peak_cpu=max(cpu for cpu, _ in samples),
                              peak_ram=max(ram for _, ram in samples))), flush=True)


if __name__ == '__main__':
    main()
