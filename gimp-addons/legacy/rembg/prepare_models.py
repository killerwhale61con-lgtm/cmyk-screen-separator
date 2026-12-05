import os
from pathlib import Path
root = Path(__file__).parent
os.environ['U2NET_HOME'] = str(root / 'models')
print('Loading AI libraries...', flush=True)
from rembg import new_session, remove
from PIL import Image
for name in ['u2net_human_seg', 'isnet-anime', 'u2net']:
    print('Preparing ' + name, flush=True)
    session = new_session(name, providers=['CPUExecutionProvider'])
    if name == 'u2net_human_seg':
        photo = Image.open(root / 'rembg-runtime/Lib/site-packages/skimage/data/astronaut.png')
        result = remove(photo, session=session)
        result.save(root / 'test-cutout.png')
        alpha = result.getchannel('A')
        assert alpha.getextrema()[0] < 10 and alpha.getextrema()[1] > 245
        print(f'Cutout verified: {result.size}, alpha range {alpha.getextrema()}', flush=True)
    del session
print('MODELS READY', flush=True)
