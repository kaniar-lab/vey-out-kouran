import sys,os,time,tempfile,sqlite3
if hasattr(time,'tzset'):os.environ['TZ']='Europe/Paris';time.tzset()
sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__))));sys.dont_write_bytecode=True
import coeur as c
from datetime import datetime,date
ts=lambda *a:datetime(*a).timestamp()
def neuf(sec=False):
    d=tempfile.mkdtemp(); return c.Stock(d+'/a',d+'/b' if sec else None),d
near=lambda a,b:abs(a-b)<1e-6
# 1 kWh = prix base
s,_=neuf(); s.ajouter(ts(2026,12,1,10),ts(2026,12,1,20),0,[100,0,0,0]); p=s.periode('mois',0,date(2026,12,24)); assert near(p['cout'],.2001) and near(p['kwh'],1)
# minuit + changement d'annee
s,_=neuf(); s.ajouter(ts(2026,12,31,22),ts(2027,1,1,6),4,[0,0,3,0])
assert near(s.periode('annee',0,date(2026,12,31))['sec'],7200); assert near(s.periode('annee',0,date(2027,1,1))['sec'],21600)
# HP/HC a cheval
s,_=neuf(); s.changer_reglages({'tarif':'hphc','plages_hc':'22:30-06:30'}); s.ajouter(ts(2026,12,1,22),ts(2026,12,1,23),0,[1000,0,0,0])
assert near(s.periode('jour',0,date(2026,12,1))['cout'],.5*.2142+.5*.1589)
# prix change : l'historique reste
s.changer_reglages({'tarif':'base','prix_base':1}); assert near(s.periode('jour',0,date(2026,12,1))['cout'],.5*.2142+.5*.1589)
for bad in ({'prix_base':'x'},{'prix_base':-1},{'prix_base':float('nan')},{'tarif':'hphc','plages_hc':'abc'}):
    try: s.changer_reglages(bad); assert 0,bad
    except ValueError: pass
# heure d'ete : 23 et 25 barres
paris=time.localtime(ts(2026,1,1)).tm_gmtoff==3600 and time.localtime(ts(2026,7,1)).tm_gmtoff==7200  # changement d'heure : seulement a l'heure de Paris
assert not paris or len(s.periode('jour',0,date(2026,3,29))['barres'])==23 and len(s.periode('jour',0,date(2026,10,25))['barres'])==25
# purge : totaux intacts
s,_=neuf(); s.ajouter(ts(2026,1,1,1),ts(2026,1,1,2),0,[100]*4); a=s.periode('annee',0,date(2026,12,1))['cout']; s.entretien(ts(2026,12,1)); assert s.db.execute('select count(*) from heure').fetchone()[0]==0
assert near(a,s.periode('annee',0,date(2026,12,1))['cout']) and s.periode('jour',0,date(2026,1,1))['detail_expire']
# suppression / corruption : restauration
for mode in 'suppr','abime':
    s,d=neuf(True); s.ajouter(ts(2026,12,1,1),ts(2026,12,1,2),0,[100]*4); s.entretien(ts(2026,12,2)); s.fermer()
    f=d+'/a/consommation.db'
    os.remove(f) if mode=='suppr' else open(f,'wb').write(b'n'*9000)
    s=c.Stock(d+'/a',d+'/b'); assert s.periode('mois',0,date(2026,12,2))['cout']>0,mode
# veille + etats
class F:
    e=t=1000.; m=dict(charge=0,gpu=12,inactif_s=0,verrouille=False,ecran_allume=True,nb_ecrans=1)
    def horloges(s): return s.e,s.t
    def mesurer(s): return s.m
s,_=neuf(); f=F(); g=c.Suivi(s,f)
def tic(dt,sl=0,**k): f.e+=dt; f.t+=dt+sl; f.m={**f.m,**k}; g.relever(); return g.direct['etat']
assert tic(5)=='utilisation'; print('repos W',round(g.direct['watts'],1),g.direct['composants'])
assert tic(5,inactif_s=400)=='inactif' and tic(5,verrouille=True)=='verrouille' and tic(5,ecran_allume=False)=='ecran_eteint' and g.direct['composants']['ecran']==0
tic(5,3600); s.ecrire(); r=s.db.execute('select sum(sec),sum(reste) from jour where etat=4').fetchone(); assert near(r[0],3600) and near(r[1],3)
# taille sur 10 ans
s,d=neuf()
for i in range(3650):
  for e in range(5): s.attente[('jour',date.fromordinal(738000+i).isoformat(),e)]=[1.234567]*6
s.ecrire(); print('10 ans Ko',os.path.getsize(s.chemin)//1024); print('OK')
# premier lancement : profil applique une fois, historique existant jamais derange
s,d=neuf(); assert s.nouveau and not s.reglages['pret']
s.changer_reglages({'type_pc':'portable','cpu':'Intel(R) Core(TM) i5-1335U'}); assert s.reglages['cpu_max']==25 and not s.reglages['pret']
s.changer_reglages({'type_pc':'fixe','cpu':'AMD Ryzen 7 5700X 8-Core Processor','pret':True,'gpu_defaut':'60'}); assert s.reglages['cpu_max']==76 and s.reglages['gpu_defaut']==60
s.fermer(); s=c.Stock(d+'/a'); assert not s.nouveau and s.reglages['pret'] and s.reglages['cpu_max']==76
s,d=neuf(); s.ajouter(ts(2026,12,1,10),ts(2026,12,1,11),0,[1,0,0,0]); s.fermer(); s=c.Stock(d+'/a'); assert s.reglages['pret'] and not s.nouveau
print('OK premier lancement')
# apparence : memorisee, claire par defaut
s,d=neuf(); assert s.reglages['sombre'] is False; s.changer_reglages({'sombre':True}); s.fermer(); assert c.Stock(d+'/a').reglages['sombre'] is True
print('OK apparence')
