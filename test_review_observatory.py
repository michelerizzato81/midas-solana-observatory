import unittest
import observatory as o
import review_observatory as r
class Client:
 mode="live"
 def __init__(self):
  self.s,_=o.demo();self.s["source_mode"]="live_coingecko";self.s["data"]=self.s["data"][:1]
 def observatory_snapshot(self):return self.s
def transport(url,body):
 return {"jsonrpc":"2.0","id":1,"result":{"context":{"slot":12},"value":[{"owner":"1"*32,"executable":False}]}}
class Tests(unittest.TestCase):
 def test_demo(self):
  d=r.demo();self.assertEqual(d["mode"],"synthetic");self.assertEqual(d["flagged_rows"],4);self.assertEqual(d["market_requests"],0)
 def test_bounded_live_shape_with_injected_sources(self):
  d=r.review(Client(),transport,clock=lambda:o.DEMO_TIME.timestamp())
  self.assertTrue(d["passed"]);self.assertEqual(d["unique_account_states"]["observed"],1)
 def test_stale_snapshot(self):
  d=r.review(Client(),transport,clock=lambda:o.DEMO_TIME.timestamp()+301)
  self.assertFalse(d["passed"]);self.assertFalse(d["snapshot_fresh"])
 def test_missing_account_not_observed(self):
  d=r.review(Client(),lambda *a:{"id":1,"result":{"context":{"slot":12},"value":[None]}},clock=lambda:o.DEMO_TIME.timestamp())
  self.assertFalse(d["passed"]);self.assertEqual(d["unique_account_states"]["absent_at_reported_slot"],1)
 def test_wrong_mode(self):
  c=Client();c.mode="synthetic"
  with self.assertRaises(ValueError):r.review(c,transport)
 def test_rpc_scope_and_budget(self):
  a=["1"*32];calls=[]
  f=r.checked_rpc(a,lambda u,p:(calls.append(p),transport(u,p))[1])
  body={"jsonrpc":"2.0","id":1,"method":"getMultipleAccounts","params":[a,{"encoding":"base64","dataSlice":{"offset":0,"length":0},"commitment":"finalized"}]}
  with self.assertRaises(ValueError):f(o.RPC,{"Content-Type":"application/json"},{**body,"method":"sendTransaction"})
  with self.assertRaises(ValueError):f(o.RPC,{"Content-Type":"application/json"},{**body,"id":True})
  f(o.RPC,{"Content-Type":"application/json"},body)
  with self.assertRaises(ValueError):f(o.RPC,{"Content-Type":"application/json"},body)
  self.assertEqual(len(calls),1)
 def test_invalid_rpc_response(self):
  with self.assertRaises(ValueError):r.review(Client(),lambda *a:{"id":True,"result":{}},clock=lambda:o.DEMO_TIME.timestamp())
 def test_oversize_market_scope(self):
  c=Client();c.s["data"]*=21
  with self.assertRaises(ValueError):r.review(c,transport)
