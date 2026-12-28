"""Carte des records battus depuis le 1er janvier -> images/carte_records_ANNEE.png"""
import csv,json,collections,numpy as np,matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import patheffects as pe
from matplotlib.collections import PolyCollection
from matplotlib import font_manager as fm
from signature import signer
for q in ("Regular","Bold"):fm.fontManager.addfont(f"polices/Inter-{q}.otf")
plt.rcParams["font.family"]="Inter"
N="#1a1a1a";G="#666";CO={"absolu":"#6b0013","mensuel":"#d5301f","décadaire":"#f7a35c"}

def carte(dernier,date_fr):
    AN=dernier.year;C=collections.defaultdict(collections.Counter);F=collections.Counter()
    for r in csv.DictReader(open("donnees/journal_records.csv",encoding="utf-8-sig"),delimiter=";"):
        if int(r["date"][:4])==AN and r["battu_ou_egale"]=="battu":
            if r["sens"]=="froid":F[r["station"]]+=1
            else:C[r["station"]][r["niveau"]]+=1
    T=sum(C.values(),collections.Counter());tot=sum(T.values());froid=sum(F.values())
    K=np.cos(np.radians(46.5));P={};pos={}
    for l in csv.DictReader(open("carto/stations_carte.csv",encoding="utf-8")):
        P[l["station"]]=(float(l["lon"])*K,float(l["lat"]));pos[l["station"]]=l["position_nom"]
    fig=plt.figure(figsize=(16,9),dpi=120,facecolor="white")
    ax=fig.add_axes([.0,.005,.64,.855]);ax.set_aspect("equal");ax.axis("off")
    L=[]
    for f in json.load(open("carto/departements.geojson"))["features"]:
        g=f["geometry"]
        for p in([g["coordinates"]] if g["type"]=="Polygon" else g["coordinates"]):
            a=np.array(p[0]);L.append(np.c_[a[:,0]*K,a[:,1]])
    ax.add_collection(PolyCollection(L,facecolor="#f1efea",edgecolor="#cfcbc2",linewidth=.7))
    ax.set_xlim(-5.3*K,9.8*K);ax.set_ylim(41.25,51.2)
    fig.canvas.draw()
    ppd=ax.transData.transform((0,1))[1]-ax.transData.transform((0,0))[1]  # pixels par degre
    R=lambda n:(9+5*np.sqrt(n))/ppd if n else 10/ppd
    for s,(x,y) in sorted(P.items(),key=lambda k:-sum(C[k[0]].values())):
        n=sum(C[s].values());r=R(n)
        niv=next((k for k in CO if C[s][k]),None)
        ax.add_patch(plt.Circle((x,y),r,fc=CO.get(niv,"white"),ec="white" if n else "#888",lw=1.4,zorder=4))
        ax.text(x,y-.005,str(n),ha="center",va="center_baseline",fontsize=10+.25*n,fontweight="bold",color=N if niv in(None,"décadaire") else "white",zorder=6)
        if F[s]:
            u,v=x+r*.7+R(1)*.7,y+r*.7+R(1)*.7;ax.add_patch(plt.Circle((u,v),R(1),fc="#1f5fa8",ec="white",lw=1.4,zorder=7))
            ax.text(u,v-.005,str(F[s]),ha="center",va="center_baseline",fontsize=10,fontweight="bold",color="white",zorder=8)
        c=pos.get(s,"b");o=r+3/ppd
        dx,dy,ha,va={"b":(0,-o,"center","top"),"h":(0,o,"center","bottom"),"d":(o,0,"left","center"),"g":(-o,0,"right","center"),"br":(4/ppd,-o,"left","top")}[c]
        ax.text(x+dx,y+dy,s,ha=ha,va=va,fontsize=10.5,color="#333",zorder=5,path_effects=[pe.withStroke(linewidth=2.5,foreground="white")])
    fig.text(.03,.925,f"Records de température en {AN}"+(" : que du chaud" if tot and not froid else ""),fontsize=27,fontweight="bold",color=N)
    fig.text(.03,.878,f"Records battus dans 50 stations françaises du 1er janvier au {date_fr(dernier)}",fontsize=16,color=G)
    X=.655
    def gros(y,n,mots,coul):
        t=fig.text(X,y,str(n),fontsize=92,fontweight="bold",color=coul)
        x=t.get_window_extent(fig.canvas.get_renderer()).x1/fig.bbox.width+.02
        for k,m in enumerate(mots):fig.text(x,y+.062-.045*k,m,fontsize=24,fontweight="bold",color=N)
    gros(.66,tot,("records" if tot>1 else "record","de chaleur"),"#d5301f")
    gros(.215,froid,("records" if froid>1 else "record","de froid"),"#1f5fa8")
    a2=fig.add_axes([X,.40,.32,.22]);a2.axis("off");a2.set_xlim(0,1);a2.set_ylim(0,3)
    for i,(k,t) in enumerate((("absolu","absolus"),("mensuel","mensuels"),("décadaire","décadaires"))):
        y=2.5-i;a2.text(.13,y,str(T[k]),ha="right",va="center",fontsize=24,fontweight="bold",color=N)
        a2.scatter([.20],[y],s=330,color=CO[k]);a2.text(.26,y,t,va="center",fontsize=20,color=N)
    fig.add_artist(plt.Line2D([X,.97],[.375,.375],color="#ddd",lw=1.5))
    fig.text(X,.155,("Cercles : nombre de records par station.\nCouleur : niveau le plus élevé atteint. Records depuis 1945." if not froid else "Cercles : records de chaleur (bleu : de froid).\nCouleur : niveau le plus élevé atteint. Records depuis 1945."),fontsize=13,color=G,va="center",linespacing=1.5)
    fig.text(.97,.062,"Source : https://meteo.data.gouv.fr/ (Météo-France)",ha="right",fontsize=15,fontweight="bold",color=N)
    signer(fig,.97,.027,"Réalisation : @MeteoPedagogie",ha="right",fontsize=15,fontweight="bold",color=N)
    fig.savefig(f"images/carte_records_{AN}.png")
    plt.close(fig)
