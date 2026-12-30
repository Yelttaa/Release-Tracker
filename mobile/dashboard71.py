"""Qt affiche les mêmes indicateurs, dans le même ordre chronologique que la PWA."""
from art65 import Card,button,text,line,badge,glyph,COLORS,INK,DIM
from desktop65 import scroll,compact,panel_header,size_text
from PySide6.QtWidgets import QGridLayout,QProgressBar


class Dashboard:
    def overview(self):
        body,v=line(False,15,(2,2,9,10))
        self.canvas.addWidget(scroll(body),1)
        self.grid=QGridLayout()
        self.grid.setSpacing(12)
        self.cards=[]
        self.figures={}
        for i,(key,title,page) in enumerate((
            ("tracked","Dépôts suivis",1),("stars","Favoris",1),("updates","Mises à jour",2),
            ("active","Transferts",3),("downloads","Téléchargées",3),("failed","En erreur",1))):
            def go(k=key,n=page):
                if n==1:self.go_filtered({"tracked":"Suivis","stars":"Favoris","failed":"En erreur"}[k])
                else:self.navigate(n)
            card=Card(go,14,7)
            value=self.data.get("counts",{}).get(key,"—")
            color=COLORS["red"] if key=="failed" and value not in (0,"—") else self.accent if i==2 else INK
            count=self.figures[key]=text(value,24,color,True)
            card.col.addWidget(count)
            card.col.addWidget(text(title,12,DIM))
            self.cards.append(card)
        self.transfer_count=self.figures["active"]
        self.reflow()
        v.addLayout(self.grid)
        middle,h=line(True,15)
        self.stack_if_narrow(h,660)
        h.addWidget(self.trend(),2)
        card=Card()
        card.col.addWidget(text("Prochain contrôle",15,INK,True))
        self.clock=text("",26,self.accent,True)
        self.last=text("",12,DIM)
        self.scan=text("",12,DIM)
        self.scan.setWordWrap(True)
        for label in (self.clock,self.last,self.scan):card.col.addWidget(label)
        card.col.addStretch()
        card.col.addWidget(button("Vérifier maintenant",self.control_relay,"update"))
        h.addWidget(card,1)
        v.addWidget(middle,4)
        lower,h=line(True,15)
        self.stack_if_narrow(h,800)
        card=Card()
        panel_header(card,"Dernières publications",lambda:self.navigate(4))
        for item in self.data.get("recent",[]):
            row=next((row for row in self.rows if row[3]["source"]["id"]==item["id"]),None)
            if not row:continue
            bar,b=line(True)
            b.addWidget(self.avatar(row[0]))
            b.addWidget(text(self.alias(row[0]),14,INK,True,elide=True),1)
            matching=next((p for p in row[3]["source"]["releases"] if p["tag"]==item["tag"]),{})
            preview=matching.get("prerelease") or matching.get("beta") or row[3]["unified"].get("beta")==item["tag"]
            marker=badge(compact(item["tag"],13),COLORS["purple"] if preview else self.accent)
            marker.setToolTip(("Préversion" if preview else "Version stable")+" · "+item["tag"])
            b.addWidget(marker)
            b.addWidget(button("",lambda r=row:self.detail(r),"right","quiet",DIM))
            card.col.addWidget(bar)
        if not self.data.get("recent"):card.col.addWidget(text("Aucune publication reçue.",13,DIM))
        card.col.addStretch()
        h.addWidget(card,1)
        card=Card()
        panel_header(card,"Activité récente",lambda:self.navigate(5))
        for item in self.data.get("activity",[])[:3]:
            key,color=self.activity_style(item)
            bar,b=line(True,8)
            b.addWidget(glyph(key,color,16))
            b.addWidget(text(item["text"],13,color,elide=True),1)
            b.addWidget(text(self.rt.date_text(item["at"]//1000,"%d/%m  %H:%M"),12,DIM))
            card.col.addWidget(bar)
        if not self.data.get("activity"):card.col.addWidget(text("Aucune activité pour le moment.",13,DIM))
        card.col.addStretch()
        h.addWidget(card,1)
        v.addWidget(lower,3)
        v.addStretch()

    def control_relay(self):
        def done(_):
            self.say("Vérification demandée au relais.","green")
            self.refresh()
        self.submit("relay-check",lambda:self.client.change(kind="check"),done)

    def timeline(self):
        super().timeline()
        self.seen_alerts=self.read
        if self.page==5 and hasattr(self.client,"api"):
            self.event_count.parentWidget().layout().addWidget(self.toolbar_button(700,"Historique complet",self.journal,"time"))

    def update_timeline(self):
        # Le battement du PC ne doit pas refermer un filtre ni ramener à la première page.
        events=self.history_rows()
        if events==self.events and self.seen_alerts==self.read:return
        self.events=events
        self.seen_alerts=self.read
        for field,index in ((self.by_source,2),(self.by_type,5)):
            labels=[field.itemText(0)]+sorted({entry[index] for entry in events})
            if labels==[field.itemText(i) for i in range(field.count())]:continue
            current=field.currentText()
            blocked=field.blockSignals(True)
            field.clear()
            field.addItems(labels)
            field.setCurrentText(current)
            field.blockSignals(blocked)
        position=self.timeline_list.verticalScrollBar().value()
        self.draw_timeline()
        self.timeline_list.verticalScrollBar().setValue(position)

    def journal(self):
        from datetime import datetime
        from PySide6.QtWidgets import QPlainTextEdit
        box,layout=self.dialog("Historique complet",680)
        box.resize(680,560)
        content=QPlainTextEdit()
        content.setReadOnly(True)
        layout.addWidget(content)
        row,h=line(True)
        pages=[None]
        def page(cursor):
            older.setEnabled(False)
            newer.setEnabled(False)
            def display(data):
                if not box.isVisible():return
                if not data:
                    content.setPlainText("Historique indisponible. Réessaie après la reconnexion.")
                    return
                older.cursor71=data["next"]
                older.setEnabled(bool(data["next"]))
                newer.setEnabled(len(pages)>1)
                lines=[datetime.fromtimestamp(a["at"]/1000).strftime("%d/%m/%Y · %H:%M")+"   "+a["text"] for a in data["events"]]
                content.setPlainText("\n\n".join(lines) or "Aucun événement pour le moment.")
            self.submit("journal",lambda:self.client.api.send(op="desktop-history",cursor=cursor),display)
        def back():
            pages.pop()
            page(pages[-1])
        def more():
            pages.append(older.cursor71)
            page(pages[-1])
        newer=button("Plus récents",back)
        older=button("Plus anciens",more)
        h.addWidget(newer)
        h.addWidget(older)
        h.addWidget(button("Fermer",box.accept))
        layout.addWidget(row)
        box.open()
        page(None)

    def activity_style(self,item):
        key,color={"warning":("alert","orange"),"error":("close","red"),"download":("down","blue"),
                   "check":("ok","green"),"box":("box","blue"),"info":("bell","blue")}.get(item["icon"],("dot","gray"))
        if item.get("level") in ("error","danger") or item["text"].lower().startswith((
                "échec","erreur","fichier indisponible","commande refusée","dépôt inaccessible","profil plein")):
            return "close",COLORS["red"]
        return key,COLORS[color]

    def history_rows(self):
        if self.page!=5:
            rows=[]
            for key,stamp,title,body in self.alerts:
                r,p=self.publications[key]
                category="Préversion" if title.startswith("Préversion") else "Publication"
                rows.append((key,stamp,r["repo"],title,body,category,
                             f"https://github.com/{r['repo']}/releases/tag/{p['tag']}"))
            return rows
        repos={r["id"]:r["repo"] for r in self.data.get("repos",[])}
        return [(None,a["at"]//1000,repos.get(a.get("source"),"Release Tracker"),a["text"],a["text"],
                 {"download":"Téléchargement","box":"Publication","warning":"Incident","error":"Erreur",
                  "check":"Confirmation"}.get(a["icon"],"Activité"),"")
                for a in self.data.get("activity",[])]

    def stats(self):
        body,v=line(False,15,(2,2,9,10))
        self.canvas.addWidget(scroll(body),1)
        report=self.data.get("statistics",{}).get(str(self.period),{})
        bar,h=line(True,14)
        self.stack_if_narrow(h,520)
        for label,value in (("Contrôles réussis",report.get("success","—")),("Téléchargements",report.get("downloads","—")),
                            ("Volume transféré",size_text(report["bytes"]) if report else "—")):
            card=Card()
            card.col.addWidget(text(value,22,INK,True))
            card.col.addWidget(text(label,12,DIM))
            h.addWidget(card,1)
        v.addWidget(bar)
        trend=self.trend()
        trend.setMinimumHeight(252)
        v.addWidget(trend)
        card=Card()
        panel_header(card,"Dépôts les plus actifs")
        if not report.get("top"):card.col.addWidget(text("Données insuffisantes.",13,DIM))
        for count,name in report.get("top",[]):
            row,h=line(True)
            repo=next((r for r in self.data["repos"] if name in (r["repo"],r["name"])),None)
            if repo:h.addWidget(self.avatar(repo["repo"],26))
            h.addWidget(text(name,13,INK,True,elide=True),1)
            meter=QProgressBar()
            meter.setMaximum(max(1,report["top"][0][0]))
            meter.setValue(count)
            meter.setTextVisible(False)
            h.addWidget(meter,3)
            h.addWidget(text(str(count)+" publ.",12,DIM))
            card.col.addWidget(row)
        v.addWidget(card)
        v.addStretch()
