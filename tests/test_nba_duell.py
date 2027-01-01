import unittest
from nba_duell import Profil


class DuellTest(unittest.TestCase):
    def test_nur_fruehere_duelle(self):
        basis={str(i):[["A","B",{"1":[0]*5+[[4]*6+[2]*6]}]] for i in range(6)}
        daten={"1":{"B":[["1","2","G",60,10,5,12],["3","4","G",70,10,6,13]]},
               "6":{"B":[["1","5","G",9999,1,1,2]]}}
        p=Profil(basis,daten,"6")
        m=dict(wuerfe=12)
        a=p.analyse("1","B",m)
        self.assertEqual(a["id"],"2")
        self.assertEqual(a["zone"],0)
        self.assertEqual(a["pkt"],12)
        self.assertEqual(p.analyse("1","B",m,{"2"})["id"],"4")
        self.assertNotIn("id",p.analyse("1","B",m,{"2","4"}))
