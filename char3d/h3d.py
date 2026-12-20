import shutil, sys
from gradio_client import Client, handle_file
img = sys.argv[2]
def save(tag, r):
    print("RET", tag, repr(r)[:800])
    import os
    for k, f in enumerate(r):
        if isinstance(f, dict): f = f.get('path') or f.get('value') or ''
        if isinstance(f, str) and os.path.isfile(f) and not f.endswith('.html'):
            shutil.copy(f, f"{tag}_{k}_" + os.path.basename(f)); print("saved", tag, k, f)
    for k, f in []:
        if isinstance(f, str) and f.rsplit('.', 1)[-1].lower() in ('glb', 'obj', 'ply'):
            shutil.copy(f, f"{tag}_{k}." + f.rsplit('.', 1)[-1]); print("saved", tag, k, f)
kw = dict(mv_image_front=None, mv_image_back=None, mv_image_left=None, mv_image_right=None, steps=30, guidance_scale=5.0, seed=1234, octree_resolution=380, check_box_rembg=True, num_chunks=8000, randomize_seed=False)
try:
    c = Client("tencent/Hunyuan3D-2.1", verbose=False)
    save("h21all", c.predict(image=handle_file(img), api_name="/generation_all", **kw))
except Exception as e:
    print("2.1 all failed", e)
    try:
        save("h21shape", c.predict(image=handle_file(img), api_name="/shape_generation", **kw))
    except Exception as e2:
        print("2.1 shape failed", e2)
        c = Client("tencent/Hunyuan3D-2", verbose=False)
        save("h2shape", c.predict(caption=None, image=handle_file(img), api_name="/shape_generation", **kw))
