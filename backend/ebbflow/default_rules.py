"""Built-in patterns for widely known German merchants and booking terms, by category key.

Add to it freely: write patterns as `categorize.normalize` would (lower case, ae/oe/ue/ss, words
separated by single spaces); they match whole words only. Keep short or ambiguous words out.
Income categories only apply to positive amounts.
"""


def _patterns(block: str) -> list[str]:
    return [p.strip() for p in block.split(",") if p.strip()]


DEFAULT_RULES: dict[str, list[str]] = {
    "housing": _patterns("""
        miete, kaltmiete, warmmiete, mietzahlung, hausverwaltung, hausgeld, nebenkosten,
        wohnungsbaugesellschaft, wohnungsgenossenschaft, wohnbau, vonovia, deutsche wohnen,
        leg wohnen, degewo, gewobag, howoge
    """),
    "utilities": _patterns("""
        stadtwerke, vattenfall, e on, eon, rwe, enbw, ewe, lichtblick, naturstrom, yello strom,
        eprimo, octopus energy, tibber, gasag, mainova, rheinenergie, wasserbetriebe,
        wasserwerke, abfallwirtschaft, stadtreinigung, fernwaerme, stromabschlag, strom
    """),
    "groceries": _patterns("""
        rewe, edeka, aldi, lidl, penny, netto marken discount, netto markendiscount, kaufland,
        norma, globus, tegut, marktkauf, famila, combi, nahkauf, alnatura, denns, denn s,
        bio company, biomarkt, supermarkt, lebensmittel, wochenmarkt, getraenkemarkt,
        getraenke hoffmann, fristo, flaschenpost, picnic, hellofresh, knuspr, metzgerei,
        fleischerei, baeckerei, baecker, konditorei, kamps, backwerk, ditsch, back factory
    """),
    "dining": _patterns("""
        restaurant, pizzeria, gasthaus, gaststaette, imbiss, cafe, café, eiscafe, bistro, doener,
        sushi, mcdonalds, mc donalds, mcdonald s, burger king, kfc, subway, starbucks, vapiano,
        nordsee, domino s, dominos, pizza hut, lieferando, wolt, uber eats, losteria, l osteria,
        hans im glueck, peter pane, dean david
    """),
    "household": _patterns("""
        dm, dm drogerie, rossmann, budni, budnikowsky, drogerie, ikea, obi, bauhaus, hornbach,
        toom, hagebau, hagebaumarkt, baumarkt, poco, xxxlutz, hoeffner, moebel, jysk,
        daenisches bettenlager, tedi, woolworth, butlers, dehner, pflanzen koelle, fressnapf,
        zooplus, futterhaus
    """),
    "mobility": _patterns("""
        tankstelle, aral, shell, esso, totalenergies, orlen, agip, omv, avia, allguth,
        deutsche bahn, db vertrieb, db fernverkehr, db regio, bahncard, deutschlandticket, bvg,
        mvg, hvv, mvv, vvs, rmv, vrr, kvb, vgn, lvb, dvb, flixbus, flixtrain, sixt, europcar,
        share now, miles mobility, tier mobility, nextbike, freenow, free now, uber, taxi,
        parkhaus, parkgebuehr, apcoa, contipark, adac, tuev, dekra, a t u, autohaus,
        kfz werkstatt, ionity, enbw mobility
    """),
    "travel": _patterns("""
        lufthansa, eurowings, ryanair, easyjet, wizz air, condor flugdienst, booking com, airbnb,
        expedia, hotel, hostel, motel one, jugendherberge, tui, dertour, trivago, opodo,
        check24 reise
    """),
    "shopping": _patterns("""
        amazon, amzn, otto gmbh, otto payments, zalando, about you, hennes mauritz, h m hennes,
        zara, primark, takko, kik textilien, deichmann, peek cloppenburg, galeria, karstadt,
        kaufhof, breuninger, decathlon, intersport, sportscheck, mediamarkt, media markt, saturn,
        conrad electronic, cyberport, notebooksbilliger, apple store, ebay, etsy, thalia,
        hugendubel, tchibo, parfuemerie, temu, shein, aliexpress, bonprix, s oliver, esprit,
        new yorker, ernsting s family
    """),
    "health": _patterns("""
        apotheke, shop apotheke, docmorris, arztpraxis, zahnarzt, zahnarztpraxis, zahnaerzte,
        physiotherapie, krankengymnastik, klinik, klinikum, krankenhaus, fielmann, apollo optik,
        optiker, sanitaetshaus, mcfit, fitx, clever fit, fitness first, fitnessstudio,
        urban sports
    """),
    "insurance": _patterns("""
        versicherung, versicherungen, krankenversicherung, lebensversicherung,
        haftpflichtversicherung, krankenkasse, allianz, axa, huk coburg, huk24, ergo, debeka,
        signal iduna, r v versicherung, cosmosdirekt, cosmos direkt, provinzial, gothaer, hdi,
        lvm, devk, generali, barmenia, adac versicherung
    """),
    "telecom": _patterns("""
        telekom, vodafone, o2, telefonica, 1 1 telecom, 1und1, congstar, freenet, mobilcom,
        drillisch, pyur, unitymedia, m net, netcologne, aldi talk, lidl connect, mobilfunk
    """),
    "entertainment": _patterns("""
        netflix, spotify, disney plus, disneyplus, amazon prime, prime video, dazn,
        sky deutschland, rtl plus, youtube premium, apple com bill, audible, deezer,
        steampowered, steam games, playstation, nintendo, xbox, kino, cinemaxx, cinestar,
        uci kinowelt, theater, museum, eventim, ticketmaster, zoo, schwimmbad, therme
    """),
    "education": _patterns("""
        universitaet, hochschule, volkshochschule, vhs, semesterbeitrag, fahrschule,
        musikschule, sprachschule, nachhilfe, udemy, coursera, duolingo, babbel
    """),
    "children": _patterns("""
        kita, kindergarten, kindertagesstaette, schulgeld, babymarkt, baby walz, smyths toys,
        mytoys, jako o, spielwaren
    """),
    "gifts": _patterns("""
        spende, unicef, aerzte ohne grenzen, sos kinderdorf, wwf, greenpeace, fleurop, blumen
    """),
    "fees": _patterns("""
        kontofuehrung, kontofuehrungsgebuehr, kontoentgelt, entgeltabrechnung, sollzinsen,
        ueberziehungszinsen, mahngebuehr, bearbeitungsgebuehr, auslandseinsatzentgelt,
        rundfunk ard zdf, rundfunkbeitrag, beitragsservice
    """),
    "taxes": _patterns("""
        finanzamt, finanzkasse, steuerkasse, hauptzollamt, bundeskasse, kfz steuer, grundsteuer,
        einkommensteuer
    """),
    "cash": _patterns("""
        geldautomat, bargeldauszahlung, bargeldabhebung, bargeld, atm
    """),
    "salary": _patterns("""
        gehalt, lohn, bezuege, besoldung, gehaltszahlung, lohnabrechnung, gehaltsabrechnung
    """),
    "benefits": _patterns("""
        kindergeld, familienkasse, elterngeld, arbeitslosengeld, bundesagentur fuer arbeit,
        jobcenter, rentenservice, deutsche rentenversicherung, bafoeg, wohngeld, krankengeld,
        pflegegeld
    """),
    "capital_income": _patterns("""
        zinsen, habenzinsen, zinsgutschrift, dividende, ertraegnisgutschrift
    """),
    "transfer": _patterns("""
        umbuchung, uebertrag
    """),
    "card_settlement": _patterns("""
        kreditkartenabrechnung, kreditkarten abrechnung, ausgleich kreditkarte
    """),
    "savings": _patterns("""
        trade republic, scalable capital, sparplan, wertpapiersparplan, flatex, smartbroker,
        bausparkasse, bausparvertrag, schwaebisch hall, weltsparen, raisin
    """),
}
