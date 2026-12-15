//! Arithmetic typed in the search field. Accepts comma or dot as decimal mark.

struct Parser<'a> {
    input: &'a [u8],
    pos: usize,
}

/// Evaluates an expression; `None` when it is not valid or not finite.
pub fn evaluate(text: &str) -> Option<f64> {
    // The limit also bounds recursion for nested parentheses.
    if text.len() > 200 {
        return None;
    }
    let text = text
        .replace(',', ".")
        .replace(['×', '·'], "*")
        .replace('÷', "/")
        .replace('−', "-");
    let mut parser = Parser {
        input: text.as_bytes(),
        pos: 0,
    };
    let value = parser.sum()?;
    (parser.peek().is_none() && value.is_finite()).then_some(value)
}

/// True for text that contains a binary operator and only arithmetic symbols.
pub fn looks_like_expression(text: &str) -> bool {
    let text = text.trim();
    text.starts_with(|c: char| c.is_ascii_digit() || c == '(' || c == '-')
        && text
            .chars()
            .all(|c| c.is_ascii_digit() || " +-*/^%(),.×·÷−".contains(c))
        && text.chars().skip(1).any(|c| "+-*/^%×·÷−".contains(c))
}

/// Formats with at most 12 significant digits and a decimal comma.
pub fn format(value: f64) -> String {
    if value == 0.0 {
        return "0".into();
    }
    let magnitude = value.abs().log10().floor() as i32;
    if !(-9..15).contains(&magnitude) {
        return format!("{value:.6e}").replace('.', ",");
    }
    let decimals = (11 - magnitude).clamp(0, 20) as usize;
    let text = format!("{value:.decimals$}");
    if text.contains('.') {
        text.trim_end_matches('0')
            .trim_end_matches('.')
            .replace('.', ",")
    } else {
        text
    }
}

impl Parser<'_> {
    fn peek(&mut self) -> Option<u8> {
        while self.input.get(self.pos) == Some(&b' ') {
            self.pos += 1;
        }
        self.input.get(self.pos).copied()
    }
    fn take(&mut self, expected: u8) -> bool {
        let found = self.peek() == Some(expected);
        self.pos += usize::from(found);
        found
    }
    fn sum(&mut self) -> Option<f64> {
        let mut value = self.product()?;
        loop {
            if self.take(b'+') {
                value += self.product()?;
            } else if self.take(b'-') {
                value -= self.product()?;
            } else {
                return Some(value);
            }
        }
    }
    fn product(&mut self) -> Option<f64> {
        let mut value = self.unary()?;
        loop {
            if self.take(b'*') {
                value *= self.unary()?;
            } else if self.take(b'/') {
                value /= self.unary()?;
            } else {
                return Some(value);
            }
        }
    }
    fn unary(&mut self) -> Option<f64> {
        if self.take(b'-') {
            return Some(-self.unary()?);
        }
        let mut base = self.atom()?;
        while self.take(b'%') {
            base /= 100.0;
        }
        if self.take(b'^') {
            return Some(base.powf(self.unary()?));
        }
        Some(base)
    }
    fn atom(&mut self) -> Option<f64> {
        if self.take(b'(') {
            let value = self.sum()?;
            return self.take(b')').then_some(value);
        }
        self.peek()?;
        let start = self.pos;
        while matches!(self.input.get(self.pos), Some(b'0'..=b'9' | b'.')) {
            self.pos += 1;
        }
        std::str::from_utf8(&self.input[start..self.pos])
            .ok()?
            .parse()
            .ok()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn respects_precedence_and_signs() {
        for (text, expected) in [
            ("2+3*4", "14"),
            ("(2+3)*4", "20"),
            ("-2^2", "-4"),
            ("2^3^2", "512"),
            ("2^-1", "0,5"),
            ("10/4", "2,5"),
            ("0,1+0,2", "0,3"),
            ("200*10%", "20"),
            ("6 × 7", "42"),
            ("5-5", "0"),
        ] {
            assert_eq!(
                evaluate(text).map(format).as_deref(),
                Some(expected),
                "{text}"
            );
        }
    }

    #[test]
    fn rejects_invalid_expressions() {
        for text in ["", "1/0", "2+", "(1", "1)", "1..2", "abc", "2 3"] {
            assert_eq!(evaluate(text), None, "{text}");
        }
        assert_eq!(evaluate(&"(".repeat(100_000)), None);
        assert_eq!(evaluate(&"(".repeat(200)), None);
    }

    #[test]
    fn does_not_mistake_names_for_expressions() {
        assert!(looks_like_expression("2+2"));
        for text in ["2", "-5", "relatorio-2", "2-1.pdf", "a+b", ".5+1", "c++"] {
            assert!(!looks_like_expression(text), "{text}");
        }
    }
}
