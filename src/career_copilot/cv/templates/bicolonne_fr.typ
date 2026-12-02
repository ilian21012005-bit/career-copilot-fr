#let data = json(bytes(sys.inputs.at("data")))
#let density = data.at("density", default: if data.at("compact", default: false) { "tight" } else { "standard" })
#let header_meta = data.at("header_meta", default: (:))
#let cv_mode = data.at("cv_mode", default: "stage_alt")

#let is_exp = density == "expanded"
#let is_tight = density == "tight"

#let font_sans = ("Source Sans 3",)
#let font_serif = ("Source Serif 4",)

#let ink_strong = rgb("#111827")
#let ink = rgb("#27272A")
#let muted = rgb("#64748B")
#let accent = rgb("#0F4C81")
#let side_bg = rgb("#F5F7FA")
#let rule_light = rgb("#E2E8F0")

#let sidebar_w = if is_tight { 50mm } else { 54mm }
#let body_size = if is_exp { 10.0pt } else if is_tight { 8.55pt } else { 9.5pt }
#let body_lead = if is_exp { 0.40em } else if is_tight { 0.30em } else { 0.36em }
#let col_top = if is_exp { 12pt } else if is_tight { 7pt } else { 10pt }

#set document(title: data.meta.title, author: data.candidate.name)
#set page(
  paper: "a4",
  margin: if is_exp { (x: 15mm, y: 13mm) } else if is_tight { (x: 11mm, y: 9mm) } else { (x: 14mm, y: 12mm) },
  header: pdf.artifact(place(top + left, rect(width: 100%, height: 2.5pt, fill: accent))),
)
#set text(
  font: font_sans,
  size: body_size,
  fill: ink,
  lang: "fr",
  ligatures: false,
  number-width: "tabular",
  hyphenate: false,
  top-edge: 0.8em,
  bottom-edge: -0.2em,
)
#set par(
  leading: body_lead,
  spacing: if is_exp { 0.60em } else if is_tight { 0.38em } else { 0.54em },
  justify: false,
)

#let wrap_url_label(lbl) = {
  let parts = lbl.split("/")
  if parts.len() <= 1 { lbl } else { parts.intersperse([/#h(0pt, weak: true)]).join() }
}

#let main_sec(title) = {
  v(if is_exp { 16pt } else if is_tight { 7.5pt } else { 13pt }, weak: true)
  block(breakable: false, sticky: true, below: if is_exp { 6pt } else if is_tight { 3pt } else { 5pt })[
    #stack(
      spacing: 2.8pt,
      text(
        font: font_sans,
        size: if is_tight { 8.3pt } else { 9.1pt },
        weight: "bold",
        fill: accent,
        tracking: 0.09em,
        upper(title),
      ),
      pdf.artifact(line(length: 100%, stroke: 0.5pt + rule_light)),
    )
  ]
}

#let side_sec(title) = {
  v(if is_exp { 13pt } else if is_tight { 6.5pt } else { 10.5pt }, weak: true)
  block(breakable: false, sticky: true, below: if is_tight { 2.8pt } else { 4pt })[
    #stack(
      spacing: 2.2pt,
      text(
        font: font_sans,
        size: if is_tight { 7.6pt } else { 8.2pt },
        weight: "bold",
        fill: accent,
        tracking: 0.09em,
        upper(title),
      ),
      pdf.artifact(line(length: 100%, stroke: 0.5pt + rule_light)),
    )
  ]
}

#let entry_head(left_body, right_text) = {
  block(breakable: false, spacing: 0pt, below: if is_tight { 1.6pt } else { 2.4pt })[
    #grid(
      columns: (1fr, auto),
      gutter: 8pt,
      align(left)[#left_body],
      if right_text != "" [
        #align(right)[#text(size: if is_tight { 7.8pt } else { 8.3pt }, weight: "medium", fill: muted)[#right_text]]
      ],
    )
  ]
}

// Partition sans doublon : Langues + Qualités -> barre latérale ; autres compétences -> colonne principale
#let lang_rows = data.skills.filter(r => r.category == "Langues")
#let qual_rows = data.skills.filter(r => r.category == "Qualités")
#let main_skills = data.skills.filter(r => r.category != "Langues" and r.category != "Qualités")

#let avail_lbl = header_meta.at("avail_label", default: "Disponibilité")
#let avail_val = header_meta.at("avail_value", default: "")
#let mob_val = header_meta.at("mobility_value", default: "")
#let role_title = header_meta.at("clean_target_role", default: header_meta.at("target_title", default: ""))

// En-tête pleine largeur propre sur fond blanc
#block(width: 100%, below: if is_tight { 5pt } else { 8pt })[
  #text(
    font: font_serif,
    size: if is_exp { 24pt } else if is_tight { 18.5pt } else { 22pt },
    weight: "bold",
    fill: ink_strong,
    tracking: -0.01em,
  )[#data.candidate.name]
  #if role_title != "" or data.candidate.subtitle_lines.len() > 0 [
    #v(2pt)
    #if role_title != "" [#text(font: font_sans, size: if is_tight { 9.0pt } else { 9.8pt }, weight: "semibold", fill: accent)[#role_title]]
    #if role_title != "" and data.candidate.subtitle_lines.len() > 0 [#text(size: if is_tight { 8.2pt } else { 8.9pt }, fill: muted)[  ·  ]]
    #if data.candidate.subtitle_lines.len() > 0 [#text(size: if is_tight { 8.2pt } else { 8.9pt }, fill: muted)[#data.candidate.subtitle_lines.join("  ·  ")]]
  ]
]
#pdf.artifact(line(length: 100%, stroke: 0.6pt + rule_light))
#v(if is_tight { 3.5pt } else { 5.5pt })

#let sidebar_col = block(
  width: 100%,
  height: 1fr,
  fill: side_bg,
  stroke: (right: 0.5pt + rule_light),
  inset: (x: if is_tight { 8.5pt } else { 10pt }, top: col_top, bottom: 9pt),
)[
  #set text(size: if is_exp { 8.9pt } else if is_tight { 7.85pt } else { 8.55pt }, fill: ink)
  #set par(leading: if is_tight { 0.28em } else { 0.34em }, spacing: if is_tight { 0.36em } else { 0.46em })

  #side_sec("Coordonnées")
  #for c in data.candidate.contacts [
    #let disp = c.at("short_label", default: c.label)
    #block(spacing: if is_tight { 2.2pt } else { 3.2pt })[
      #if c.url != "" {
        link(c.url)[#text(fill: accent)[#wrap_url_label(disp)]]
      } else {
        text(fill: ink)[#disp]
      }
    ]
  ]

  #if avail_val != "" or mob_val != "" [
    #side_sec(avail_lbl)
    #block(
      width: 100%,
      fill: white,
      stroke: (left: 2pt + accent, rest: 0.5pt + rule_light),
      radius: (right: 2pt),
      inset: (x: 6.5pt, y: if is_tight { 4.2pt } else { 5.5pt }),
    )[
      #if avail_val != "" [
        #text(weight: "semibold", size: if is_tight { 7.85pt } else { 8.5pt }, fill: ink_strong)[#avail_val]
      ]
      #if avail_val != "" and mob_val != "" [
        #v(2.5pt)
      ]
      #if mob_val != "" [
        #text(size: if is_tight { 7.5pt } else { 8.0pt }, fill: muted)[Mobilité : #mob_val]
      ]
    ]
  ]

  #if data.education.len() > 0 [
    #side_sec("Formation")
    #for edu in data.education [
      #block(breakable: false, spacing: if is_tight { 2pt } else { 3pt })[
        #text(weight: "semibold", size: if is_tight { 8.0pt } else { 8.65pt }, fill: ink_strong)[#edu.degree]
        #if edu.school != "" [\ #text(size: if is_tight { 7.6pt } else { 8.15pt }, fill: muted)[#edu.school]]
        #if edu.period != "" [\ #text(size: if is_tight { 7.4pt } else { 7.9pt }, fill: muted)[#edu.period]]
        #if edu.at("details", default: "") != "" [\ #text(size: if is_tight { 7.3pt } else { 7.8pt }, style: "italic", fill: muted)[#edu.details]]
      ]
    ]
  ]

  #if lang_rows.len() > 0 [
    #side_sec("Langues")
    #for row in lang_rows [
      #for item in row.items [
        #block(spacing: if is_tight { 2pt } else { 3pt })[
          #box(baseline: -1.5pt, pdf.artifact(rect(width: 2.8pt, height: 2.8pt, fill: accent)))#h(4.5pt)#item
        ]
      ]
    ]
  ]

  #if qual_rows.len() > 0 [
    #side_sec("Savoir-être")
    #for row in qual_rows [
      #for item in row.items [
        #block(spacing: if is_tight { 2pt } else { 3pt })[
          #box(baseline: -1.5pt, pdf.artifact(rect(width: 2.8pt, height: 2.8pt, fill: accent)))#h(4.5pt)#item
        ]
      ]
    ]
  ]
]

#let main_col = block(
  width: 100%,
  inset: (left: if is_tight { 10pt } else { 12pt }, top: col_top, bottom: 9pt),
)[
  #main_sec("Profil")
  #par(leading: if is_tight { 0.31em } else { 0.38em })[#data.profile.summary]

  #if data.experiences.len() > 0 [
    #main_sec("Expériences professionnelles")
    #for exp in data.experiences [
      #block(breakable: false)[
        #if is_tight [
          #entry_head(
            [#text(weight: "semibold", fill: ink_strong)[#if exp.role != "" { exp.role } else { exp.company }]#if exp.company != "" and exp.role != "" [ #text(fill: muted)[— #exp.company#if exp.location != "" [ (#exp.location)]]]],
            exp.period,
          )
        ] else [
          #entry_head(
            [#text(weight: "semibold", size: 9.8pt, fill: ink_strong)[#if exp.role != "" { exp.role } else { exp.company }]],
            exp.period,
          )
          #if exp.company != "" and exp.role != "" [
            #block(spacing: 0pt, below: 2.8pt)[
              #text(size: 8.7pt, style: "italic", fill: muted)[#exp.company#if exp.location != "" [ · #exp.location]]
            ]
          ]
        ]
        #if exp.bullets.len() > 0 [
          #list(
            marker: text(fill: muted, size: 8.0pt)[•],
            indent: 0pt,
            body-indent: 0.52em,
            spacing: if is_exp { 3.5pt } else if is_tight { 1.7pt } else { 2.8pt },
            tight: true,
            ..exp.bullets.map(b => [#b]),
          )
        ]
      ]
      #v(if is_exp { 9pt } else if is_tight { 3pt } else { 6.5pt }, weak: true)
    ]
  ]

  #if data.projects.len() > 0 [
    #main_sec("Projets techniques")
    #for p in data.projects [
      #let link_part = if p.at("url_label", default: "") != "" {
        if p.at("url", default: "") != "" { link(p.url)[#text(fill: accent)[#p.url_label]] } else { p.url_label }
      } else { "" }
      #let stack_str = p.at("stack", default: "")
      #block(breakable: false)[
        #block(spacing: 0pt, below: if is_tight { 1.8pt } else { 2.6pt })[
          #text(weight: "semibold", size: if is_tight { 8.7pt } else { 9.6pt }, fill: ink_strong)[#p.name]
          #if stack_str != "" or link_part != "" [
            \ #text(size: if is_tight { 7.7pt } else { 8.3pt }, fill: muted)[
              #stack_str#if stack_str != "" and link_part != "" [  ·  ]#link_part
            ]
          ]
        ]
        #if p.bullets.len() > 0 [
          #list(
            marker: text(fill: muted, size: 8.0pt)[•],
            indent: 0pt,
            body-indent: 0.52em,
            spacing: if is_exp { 3.2pt } else if is_tight { 1.6pt } else { 2.6pt },
            tight: true,
            ..p.bullets.map(b => [#b]),
          )
        ]
      ]
      #v(if is_exp { 8pt } else if is_tight { 2.5pt } else { 5.5pt }, weak: true)
    ]
  ]

  #if data.facts.len() > 0 [
    #main_sec("Atouts & Réalisations")
    #list(
      marker: text(fill: muted, size: 8.0pt)[•],
      indent: 0pt,
      body-indent: 0.52em,
      spacing: if is_exp { 3.4pt } else if is_tight { 1.7pt } else { 2.8pt },
      tight: true,
      ..data.facts.map(f => [#f]),
    )
  ]

  #if main_skills.len() > 0 [
    #main_sec("Compétences")
    #if is_exp and main_skills.len() <= 2 [
      #for row in main_skills [
        #block(spacing: 4pt)[*#text(fill: ink_strong)[#row.category]*]
        #grid(
          columns: (1fr, 1fr),
          column-gutter: 10pt,
          row-gutter: 4.5pt,
          ..row.items.map(item => [#box(baseline: -1.5pt, pdf.artifact(rect(width: 2.8pt, height: 2.8pt, fill: accent)))#h(4.5pt)#item]),
        )
        #v(5pt, weak: true)
      ]
    ] else [
      #grid(
        columns: (38mm, 1fr),
        column-gutter: 8pt,
        row-gutter: if is_exp { 5pt } else if is_tight { 2.4pt } else { 4pt },
        ..main_skills.map(row => (
          text(weight: "semibold", size: if is_tight { 8.2pt } else { 8.9pt }, fill: ink_strong)[#row.category],
          text(size: if is_tight { 8.2pt } else { 8.9pt }, fill: ink)[#row.items.join(" · ")],
        )).flatten()
      )
    ]
  ]
]

#grid(
  columns: (sidebar_w, 1fr),
  gutter: 0pt,
  sidebar_col,
  main_col,
)
