name: "Quarry Park"
version: 1
crs: "OGC:CRS84"
limits_by: ["state"]
kind: {

  Section: {
    about: "The section on the inventory."
    survey_day: {holds: "whole number", about: "Days since 2020-01-01."}
    surveyor: {holds: "text", about: "Initials on the field sheet."}
    state: {choice: ["open", "closed", "work"], about: "Public access that day."}
    section: {link: "Section", may_be_none: true, about: "Enclosing section. None at the root."}
  }

  Bench: {
    about: "The bench on the inventory."
    survey_day: {holds: "whole number", about: "Days since 2020-01-01."}
    surveyor: {holds: "text", about: "Initials on the field sheet."}
    state: {choice: ["open", "closed", "work"], about: "Public access that day."}
    section: {link: "Section", may_be_none: true, about: "Enclosing section. None at the root."}
  }

  DrinkingTap: {
    about: "The drinking tap on the inventory."
    survey_day: {holds: "whole number", about: "Days since 2020-01-01."}
    surveyor: {holds: "text", about: "Initials on the field sheet."}
    state: {choice: ["open", "closed", "work"], about: "Public access that day."}
    section: {link: "Section", may_be_none: true, about: "Enclosing section. None at the root."}
  }

  Lamp: {
    about: "The lamp on the inventory."
    survey_day: {holds: "whole number", about: "Days since 2020-01-01."}
    surveyor: {holds: "text", about: "Initials on the field sheet."}
    state: {choice: ["open", "closed", "work"], about: "Public access that day."}
    section: {link: "Section", may_be_none: true, about: "Enclosing section. None at the root."}
  }

  Gate: {
    about: "The gate on the inventory."
    survey_day: {holds: "whole number", about: "Days since 2020-01-01."}
    surveyor: {holds: "text", about: "Initials on the field sheet."}
    state: {choice: ["open", "closed", "work"], about: "Public access that day."}
    section: {link: "Section", may_be_none: true, about: "Enclosing section. None at the root."}
  }

  Pier: {
    about: "The pier on the inventory."
    survey_day: {holds: "whole number", about: "Days since 2020-01-01."}
    surveyor: {holds: "text", about: "Initials on the field sheet."}
    state: {choice: ["open", "closed", "work"], about: "Public access that day."}
    section: {link: "Section", may_be_none: true, about: "Enclosing section. None at the root."}
  }

  Path: {
    about: "The path on the inventory."
    survey_day: {holds: "whole number", about: "Days since 2020-01-01."}
    surveyor: {holds: "text", about: "Initials on the field sheet."}
    state: {choice: ["open", "closed", "work"], about: "Public access that day."}
    section: {link: "Section", may_be_none: true, about: "Enclosing section. None at the root."}
  }

  Bridge: {
    about: "The bridge on the inventory."
    survey_day: {holds: "whole number", about: "Days since 2020-01-01."}
    surveyor: {holds: "text", about: "Initials on the field sheet."}
    state: {choice: ["open", "closed", "work"], about: "Public access that day."}
    section: {link: "Section", may_be_none: true, about: "Enclosing section. None at the root."}
  }

  Boat: {
    about: "The boat on the inventory."
    survey_day: {holds: "whole number", about: "Days since 2020-01-01."}
    surveyor: {holds: "text", about: "Initials on the field sheet."}
    state: {choice: ["open", "closed", "work"], about: "Public access that day."}
    section: {link: "Section", may_be_none: true, about: "Enclosing section. None at the root."}
  }

  Tree: {
    about: "The tree on the inventory."
    survey_day: {holds: "whole number", about: "Days since 2020-01-01."}
    surveyor: {holds: "text", about: "Initials on the field sheet."}
    state: {choice: ["open", "closed", "work"], about: "Public access that day."}
    section: {link: "Section", may_be_none: true, about: "Enclosing section. None at the root."}
  }

  Shelter: {
    about: "The shelter on the inventory."
    survey_day: {holds: "whole number", about: "Days since 2020-01-01."}
    surveyor: {holds: "text", about: "Initials on the field sheet."}
    state: {choice: ["open", "closed", "work"], about: "Public access that day."}
    section: {link: "Section", may_be_none: true, about: "Enclosing section. None at the root."}
  }

  Fountain: {
    about: "The fountain on the inventory."
    survey_day: {holds: "whole number", about: "Days since 2020-01-01."}
    surveyor: {holds: "text", about: "Initials on the field sheet."}
    state: {choice: ["open", "closed", "work"], about: "Public access that day."}
    section: {link: "Section", may_be_none: true, about: "Enclosing section. None at the root."}
  }

  Court: {
    about: "The court on the inventory."
    survey_day: {holds: "whole number", about: "Days since 2020-01-01."}
    surveyor: {holds: "text", about: "Initials on the field sheet."}
    state: {choice: ["open", "closed", "work"], about: "Public access that day."}
    section: {link: "Section", may_be_none: true, about: "Enclosing section. None at the root."}
  }

  Fence: {
    about: "The fence on the inventory."
    survey_day: {holds: "whole number", about: "Days since 2020-01-01."}
    surveyor: {holds: "text", about: "Initials on the field sheet."}
    state: {choice: ["open", "closed", "work"], about: "Public access that day."}
    section: {link: "Section", may_be_none: true, about: "Enclosing section. None at the root."}
  }

  Bin: {
    about: "The bin on the inventory."
    survey_day: {holds: "whole number", about: "Days since 2020-01-01."}
    surveyor: {holds: "text", about: "Initials on the field sheet."}
    state: {choice: ["open", "closed", "work"], about: "Public access that day."}
    section: {link: "Section", may_be_none: true, about: "Enclosing section. None at the root."}
  }

  Sign: {
    about: "The sign on the inventory."
    survey_day: {holds: "whole number", about: "Days since 2020-01-01."}
    surveyor: {holds: "text", about: "Initials on the field sheet."}
    state: {choice: ["open", "closed", "work"], about: "Public access that day."}
    section: {link: "Section", may_be_none: true, about: "Enclosing section. None at the root."}
  }

  Kiosk: {
    about: "The kiosk on the inventory."
    survey_day: {holds: "whole number", about: "Days since 2020-01-01."}
    surveyor: {holds: "text", about: "Initials on the field sheet."}
    state: {choice: ["open", "closed", "work"], about: "Public access that day."}
    section: {link: "Section", may_be_none: true, about: "Enclosing section. None at the root."}
  }

  Bed: {
    about: "The bed on the inventory."
    survey_day: {holds: "whole number", about: "Days since 2020-01-01."}
    surveyor: {holds: "text", about: "Initials on the field sheet."}
    state: {choice: ["open", "closed", "work"], about: "Public access that day."}
    section: {link: "Section", may_be_none: true, about: "Enclosing section. None at the root."}
  }

  Arch: {
    about: "The arch on the inventory."
    survey_day: {holds: "whole number", about: "Days since 2020-01-01."}
    surveyor: {holds: "text", about: "Initials on the field sheet."}
    state: {choice: ["open", "closed", "work"], about: "Public access that day."}
    section: {link: "Section", may_be_none: true, about: "Enclosing section. None at the root."}
  }

  Maze: {
    about: "The maze on the inventory."
    survey_day: {holds: "whole number", about: "Days since 2020-01-01."}
    surveyor: {holds: "text", about: "Initials on the field sheet."}
    state: {choice: ["open", "closed", "work"], about: "Public access that day."}
    section: {link: "Section", may_be_none: true, about: "Enclosing section. None at the root."}
  }

  Slide: {
    about: "The slide on the inventory."
    survey_day: {holds: "whole number", about: "Days since 2020-01-01."}
    surveyor: {holds: "text", about: "Initials on the field sheet."}
    state: {choice: ["open", "closed", "work"], about: "Public access that day."}
    section: {link: "Section", may_be_none: true, about: "Enclosing section. None at the root."}
  }

  Ramp: {
    about: "The ramp on the inventory."
    survey_day: {holds: "whole number", about: "Days since 2020-01-01."}
    surveyor: {holds: "text", about: "Initials on the field sheet."}
    state: {choice: ["open", "closed", "work"], about: "Public access that day."}
    section: {link: "Section", may_be_none: true, about: "Enclosing section. None at the root."}
  }

  Rail: {
    about: "The rail on the inventory."
    survey_day: {holds: "whole number", about: "Days since 2020-01-01."}
    surveyor: {holds: "text", about: "Initials on the field sheet."}
    state: {choice: ["open", "closed", "work"], about: "Public access that day."}
    section: {link: "Section", may_be_none: true, about: "Enclosing section. None at the root."}
  }

  Swing: {
    about: "The swing on the inventory."
    survey_day: {holds: "whole number", about: "Days since 2020-01-01."}
    surveyor: {holds: "text", about: "Initials on the field sheet."}
    state: {choice: ["open", "closed", "work"], about: "Public access that day."}
    section: {link: "Section", may_be_none: true, about: "Enclosing section. None at the root."}
  }

  Dock: {
    about: "The dock on the inventory."
    survey_day: {holds: "whole number", about: "Days since 2020-01-01."}
    surveyor: {holds: "text", about: "Initials on the field sheet."}
    state: {choice: ["open", "closed", "work"], about: "Public access that day."}
    section: {link: "Section", may_be_none: true, about: "Enclosing section. None at the root."}
  }
}
