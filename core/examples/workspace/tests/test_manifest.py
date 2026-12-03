import unittest,sys,pathlib,os
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'core'))
os.environ['NEON_PRODUCT']='product.product'
class ManifestTests(unittest.TestCase):
    def test_policy(self):
        from neon_core import access
        self.assertTrue(access.can_read('admin','accounts'))
        self.assertNotIn('tasks',access.WRITE['viewer'])
