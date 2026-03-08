import sys, subprocess
subprocess.check_call([sys.executable, '-m', 'pip', 'install', '-q', 'pyntcore'])

import ntcore, time

HOST = '192.168.68.99'
PORT = 5810

inst = ntcore.NetworkTableInstance.getDefault()
inst.setServer(HOST, PORT)
inst.startClient4('receiver')

print(f'Connecting to {HOST}:{PORT} ...')
for _ in range(50):
    if inst.isConnected(): break
    time.sleep(0.1)

if not inst.isConnected():
    raise SystemExit(f'Could not connect to {HOST}:{PORT}')

print('Connected!\n')

t   = inst.getTable('SVTVision')
nb  = t.getSubTable('nearest_ball')

hello    = t.getStringTopic('hello').subscribe('')
rand     = t.getDoubleTopic('random').subscribe(0.0)
detected = nb.getBooleanTopic('detected').subscribe(False)
dist     = nb.getDoubleTopic('distance_m').subscribe(0.0)
bearing  = nb.getDoubleTopic('bearing_deg').subscribe(0.0)
conf     = nb.getDoubleTopic('confidence').subscribe(0.0)
count    = t.getIntegerTopic('ball_count').subscribe(0)
fps      = t.getSubTable('pipeline').getDoubleTopic('fps').subscribe(0.0)
health   = t.getSubTable('pipeline').getStringTopic('health').subscribe('')

while True:
    print(
        f"hello={hello.get()!r}  rand={rand.get():.3f}  "
        f"detected={detected.get()}  dist={dist.get():.2f}m  "
        f"bearing={bearing.get():.1f}°  conf={conf.get():.2f}  "
        f"balls={count.get()}  fps={fps.get():.1f}  health={health.get()}"
    )
    time.sleep(0.5)
