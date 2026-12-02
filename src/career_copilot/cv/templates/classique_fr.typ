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
#let rule_light = rgb("#CBD5E1")

#let body_size = if is_exp { 10.2pt } else if is_tight { 8.85pt } else { 9.75pt }
#let body_lead = if is_exp { 0.40em } else if is_tight { 0.30em } else { 0.36em }
#let sec_gap = if is_exp { 16pt } else if is_tight { 8pt } else { 13pt }

#set document(title: data.meta.title, author: data.candidate.name)
#set page(
  paper: "a4",
  margin: if is_exp { (x: 17mm, y: 15.5mm) } else if is_tight { (x: 12.5mm, y: 10mm) } else { (x: 16mm, y: 14mm) },
  header: pdf.artifact(place(top + left, rect(width: 100%, height: 2pt, fill: accent))),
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
  spacing: if is_exp { 0.62em } else if is_tight { 0.38em } else { 0.54em },
  justify: false,
)

#let sec(title) = {
  v(sec_gap, weak: true)
  block(breakable: false, sticky: true, below: if is_exp { 6pt } else if is_tight { 3.2pt } else { 5pt })[
    #stack(
      spacing: 3pt,
      text(
        font: font_sans,
        size: if is_exp { 10pt } else if is_tight { 8.8pt } else { 9.5pt },
        weight: "bold",
        fill: accent,
        tracking: 0.09em,
        upper(title),
      ),
      pdf.artifact(
        grid(
          columns: (26pt, 1fr),
          align: horizon,
          rect(width: 26pt, height: 1.2pt, fill: accent),
          line(length: 100%, stroke: 0.5pt + rule_light),
        )
      ),
    )
  ]
}

#let entry_head(left_body, right_text, right_w: auto) = {
  block(breakable: false, spacing: 0pt, below: if is_tight { 1.8pt } else { 2.6pt })[
    #grid(
      columns: (1fr, right_w),
      gutter: 8pt,
      align(left)[#left_body],
      if right_text != "" [
        #align(right)[
          #text(size: if is_tight { 8.0pt } else { 8.6pt }, weight: "medium", fill: muted)[#right_text]
        ]
      ],
    )
  ]
}

// En-tête éditorial centré
#align(center)[
  #text(
    font: font_serif,
    size: if is_exp { 25pt } else if is_tight { 18.5pt } else { 22.5pt },
    weight: "bold",
    fill: ink_strong,
    tracking: -0.01em,
  )[#data.candidate.name]
  #let target = header_meta.at("target_title", default: "")
  #if target != "" [
    #v(if is_tight { 1.5pt } else { 2.5pt })
    #text(
      font: font_sans,
      size: if is_exp { 10pt } else if is_tight { 8.6pt } else { 9.2pt },
      weight: "semibold",
      fill: accent,
    )[#target]
  ]
  #if data.candidate.subtitle_lines.len() > 0 [
    #v(1.5pt)
    #text(size: if is_tight { 8.1pt } else { 8.8pt }, fill: muted)[#data.candidate.subtitle_lines.join("  ·  ")]
  ]
  #if data.candidate.contacts.len() > 0 [
    #v(2pt)
    #text(size: if is_tight { 8.0pt } else { 8.6pt }, fill: muted)[
      #data.candidate.contacts.map(c => {
        if c.url != "" { link(c.url)[#c.label] } else { c.label }
      }).join("  ·  ")
    ]
  ]
]

#v(if is_tight { 4.5pt } else { 7pt })
#pdf.artifact(line(length: 100%, stroke: 0.6pt + rule_light))

#sec(if cv_mode == "job_non_it" { "Profil & Disponibilités" } else { "Profil" })
#par(leading: if is_tight { 0.32em } else { 0.38em })[#data.profile.summary]
#let avail_lbl = header_meta.at("avail_label", default: "")
#let avail_val = header_meta.at("avail_value", default: "")
#let mob = header_meta.at("mobility_value", default: "")
#if avail_val != "" or mob != "" [
  #par(spacing: if is_tight { 2.2pt } else { 3.2pt })[
    #text(size: if is_tight { 8.1pt } else { 8.7pt }, fill: ink)[
      #if cv_mode == "job_non_it" and avail_val != "" [*#avail_lbl :* #avail_val#if mob != "" [ · *Mobilité :* #mob]] else if mob != "" [*Mobilité :* #mob]
    ]
  ]
]

#if data.education.len() > 0 [
  #sec("Formation")
  #for edu in data.education [
    #block(breakable: false)[
      #entry_head(
        [#text(weight: "semibold", size: if is_tight { 9.0pt } else { 9.9pt }, fill: ink_strong)[#edu.degree]#if edu.school != "" [ #text(fill: muted)[— #edu.school]]],
        edu.period,
      )
      #if edu.at("details", default: "") != "" [
        #text(size: if is_tight { 8.1pt } else { 8.8pt }, style: "italic", fill: muted)[#edu.details]
      ]
    ]
    #v(if is_exp { 6pt } else if is_tight { 2.2pt } else { 4.2pt }, weak: true)
  ]
]

#if data.experiences.len() > 0 [
  #sec("Expériences professionnelles")
  #for exp in data.experiences [
    #block(breakable: false)[
      #if is_tight [
        #entry_head(
          [#text(weight: "semibold", fill: ink_strong)[#if exp.role != "" { exp.role } else { exp.company }]#if exp.company != "" and exp.role != "" [ #text(fill: muted)[— #exp.company#if exp.location != "" [ (#exp.location)]]]],
          exp.period,
        )
      ] else [
        #entry_head(
          [#text(weight: "semibold", size: 10pt, fill: ink_strong)[#if exp.role != "" { exp.role } else { exp.company }]],
          exp.period,
        )
        #if exp.company != "" and exp.role != "" [
          #block(spacing: 0pt, below: 3pt)[
            #text(size: 9.0pt, style: "italic", fill: muted)[#exp.company#if exp.location != "" [ · #exp.location]]
          ]
        ]
      ]
      #if exp.bullets.len() > 0 [
        #list(
          marker: text(fill: muted, size: 8.2pt)[•],
          indent: 0pt,
          body-indent: 0.55em,
          spacing: if is_exp { 3.5pt } else if is_tight { 1.8pt } else { 2.9pt },
          tight: true,
          ..exp.bullets.map(b => [#b]),
        )
      ]
    ]
    #v(if is_exp { 9pt } else if is_tight { 3.2pt } else { 6.5pt }, weak: true)
  ]
]

#if data.projects.len() > 0 [
  #sec("Projets techniques")
  #for p in data.projects [
    #let link_part = if p.at("url_label", default: "") != "" {
      if p.at("url", default: "") != "" { link(p.url)[#text(fill: accent, size: if is_tight { 7.9pt } else { 8.4pt })[#p.url_label]] } else { p.url_label }
    } else { "" }
    #let stack_str = p.at("stack", default: "")
    #block(breakable: false)[
      #entry_head(
        [#text(weight: "semibold", size: if is_tight { 9.0pt } else { 9.8pt }, fill: ink_strong)[#p.name]#if stack_str != "" [ #text(size: if is_tight { 8.0pt } else { 8.7pt }, fill: muted)[— #stack_str]]],
        link_part,
      )
      #if p.bullets.len() > 0 [
        #list(
          marker: text(fill: muted, size: 8.2pt)[•],
          indent: 0pt,
          body-indent: 0.55em,
          spacing: if is_exp { 3.2pt } else if is_tight { 1.7pt } else { 2.7pt },
          tight: true,
          ..p.bullets.map(b => [#b]),
        )
      ]
    ]
    #v(if is_exp { 8pt } else if is_tight { 2.6pt } else { 5.5pt }, weak: true)
  ]
]

#if data.facts.len() > 0 [
  #sec("Atouts & Réalisations")
  #list(
    marker: text(fill: muted, size: 8.2pt)[•],
    indent: 0pt,
    body-indent: 0.55em,
    spacing: if is_exp { 3.4pt } else if is_tight { 1.8pt } else { 2.8pt },
    tight: true,
    ..data.facts.map(f => [#f]),
  )
]

#if data.skills.len() > 0 [
  #sec("Compétences & Langues")
  #grid(
    columns: (46mm, 1fr),
    column-gutter: 9pt,
    row-gutter: if is_exp { 5pt } else if is_tight { 2.4pt } else { 4pt },
    ..data.skills.map(row => (
      text(weight: "semibold", size: if is_tight { 8.4pt } else { 9.1pt }, fill: ink_strong)[#row.category],
      text(size: if is_tight { 8.4pt } else { 9.2pt }, fill: ink)[#row.items.join(" · ")],
    )).flatten()
  )
]
