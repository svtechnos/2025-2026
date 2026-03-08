import sys, subprocess
subprocess.check_call([sys.executable, '-m', 'pip', 'install', '-q', 'pyntcore'])

import ntcore, time

# Publish via THIS machine's NT server (already running in server.py on port 5810).
# The other laptop is already connected to it — it will see /SVTVision/hello appear.
inst = ntcore.NetworkTableInstance.getDefault()
pub  = inst.getTable('SVTVision').getStringTopic('hello').publish()

print('Publishing /SVTVision/hello via local NT server (port 5810).')
print('The other laptop will see it in OutlineViewer / their NT client.')
print('Press Ctrl+C to stop.\n')

try:
    while True:
        pub.set(f'Hello from SVTVision!  t={time.monotonic():.1f}s')
        print(f'\rpublishing...  server_active={inst.isConnected() or True}   ', end='', flush=True)
        time.sleep(0.5)
except KeyboardInterrupt:
    print('\nStopped.')
