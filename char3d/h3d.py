import shutil, sys, json
from gradio_client import Client, handle_file
sp = sys.argv[1]; img = sys.argv[2]
c = Client(sp, verbose=False)
if '2.1' in sp:
    r = c.predict(image=handle_file(img), mv_image_front=None, mv_image_back=None, mv_image_left=None, mv_image_right=None, steps=30, guidance_scale=5.0, seed=1234, octree_resolution=380, check_box_rembg=True, num_chunks=8000, randomize_seed=False, api_name="/generation_all")
else:
    r = c.predict(caption=None, image=handle_file(img), mv_image_front=None, mv_image_back=None, mv_image_left=None, mv_image_right=None, steps=30, guidance_scale=5.0, seed=1234, octree_resolution=380, check_box_rembg=True, num_chunks=8000, randomize_seed=False, api_name="/generation_all")
print(r[:2], r[3] if len(r) > 3 else '')
tag = sp.split('/')[-1]
for k, f in enumerate(r[:2]):
    if f: shutil.copy(f, f"{tag}_{k}" + ('.' + f.rsplit('.', 1)[-1]))
