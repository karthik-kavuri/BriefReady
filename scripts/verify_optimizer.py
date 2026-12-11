import itertools, random, sys, json, pathlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent.parent/'backend'))
from app.services.knapsack import Item,optimize
rng=random.Random(20261211);n=1000
for trial in range(n):
 items=[Item(f'item{i:02}',rng.randint(0,20)*100,rng.randint(1,5)) for i in range(rng.randint(0,9))]
 essential=rng.randint(0,10)*100; budget=essential+rng.randint(0,35)*100
 result=optimize(essential,budget,items)
 candidates=[]
 for mask in range(1<<len(items)):
  subset=[x for i,x in enumerate(items) if mask>>i&1];cost=sum(x.cost for x in subset)
  if cost<=budget-essential:candidates.append((-sum(x.value for x in subset),cost,len(subset),tuple(x.name for x in subset)))
 expected=min(candidates)[3]
 assert tuple(result.selected)==expected,(trial,result.selected,expected)
print(json.dumps({'seed':20261211,'randomized_optimizer_cases':n,'passed':n,'dependencies':False}))
