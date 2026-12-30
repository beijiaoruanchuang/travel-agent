import base64
import io
import unittest
from unittest.mock import patch

from creative import serve, vision


class VisionTests(unittest.TestCase):
    def test_batch(self):
        p = dict(id=0, caption="窗前", tags=["窗边","未知"], role="细节",risk=False)
        q = dict(p,id=1,role="凭证")
        result = vision.validate({"photos":[q,p]},2)
        self.assertEqual(result[0]["tags"],["窗边"])
        self.assertTrue(result[1]["risk"])
        for photos in ([p,p],[p],[dict(p,id=-1),q],[dict(p,risk="false"),q]):
            with self.assertRaises(ValueError):
                vision.validate({"photos":photos},2)

    def test_strip_exif(self):
        from PIL import Image
        src=Image.new("RGB",(1100,600))
        raw=io.BytesIO()
        src.save(raw,"JPEG",exif=b"Exif\x00\x00private note")
        compressed=base64.b64decode(vision.clean_image(raw.getvalue()).split(",")[1])
        self.assertNotIn(b"private note",compressed)
        self.assertEqual(Image.open(io.BytesIO(compressed)).width,768)

    @patch.object(vision,"settings",return_value=("secret","model"))
    @patch.object(vision,"complete",return_value={"prefer":["背影","人物","身份"],"avoid":["人物"]})
    def test_preference_conflict(self,*_):
        self.assertEqual(vision.interpret("多放背影"),dict(prefer=["背影"],avoid=[]))
        self.assertNotIn("secret",str(serve.call("/api/status",{})))

    @unittest.skipUnless(serve.Service,"optional local B service")
    def test_confirmed(self):
        rules={"背影":1,"合影":-1}
        self.assertEqual(serve.memory(dict(scope="zine",rules=rules))["enabled"],rules)
        self.assertEqual(serve.memory(dict(scope="grid",rules={}))["enabled"],{})
        with self.assertRaises(ValueError):
            serve.memory(dict(scope="public",rules=rules))
