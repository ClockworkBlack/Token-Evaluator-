def eval_expr(s):
    class Parser:
        def __init__(self, tokens):
            self.tokens = tokens
            self.pos = 0
        
        def parse_expr(self):
            left = self.parse_term()
            while self.pos < len(self.tokens) and self.tokens[self.pos] in ['+', '-']:
                op = self.tokens[self.pos]
                self.pos += 1
                right = self.parse_term()
                if op == '+':
                    left = left + right
                else:
                    left = left - right
            return left
        
        def parse_term(self):
            left = self.parse_factor()
            while self.pos < len(self.tokens) and self.tokens[self.pos] in ['*', '/', '//', '%']:
                op = self.tokens[self.pos]
                self.pos += 1
                right = self.parse_factor()
                if op == '*':
                    left = left * right
                elif op == '/':
                    left = left / right
                elif op == '//':
                    left = left // right
                else:
                    left = left % right
            return left
        
        def parse_factor(self):
            if self.pos < len(self.tokens) and self.tokens[self.pos] in ['+', '-']:
                op = self.tokens[self.pos]
                self.pos += 1
                val = self.parse_factor()
                return -val if op == '-' else val
            return self.parse_power()
        
        def parse_power(self):
            left = self.parse_primary()
            if self.pos < len(self.tokens) and self.tokens[self.pos] == '**':
                self.pos += 1
                right = self.parse_factor()
                return left ** right
            return left
        
        def parse_primary(self):
            if self.pos >= len(self.tokens):
                raise ValueError("Unexpected end of expression")
            
            token = self.tokens[self.pos]
            
            if token == '(':
                self.pos += 1
                result = self.parse_expr()
                if self.pos >= len(self.tokens) or self.tokens[self.pos] != ')':
                    raise ValueError("Missing closing parenthesis")
                self.pos += 1
                return result
            
            try:
                self.pos += 1
                return float(token) if '.' in token else int(token)
            except ValueError:
                raise ValueError(f"Invalid token: {token}")
    
    def tokenize(s):
        tokens = []
        i = 0
        while i < len(s):
            if s[i].isspace():
                i += 1
            elif s[i] in '()':
                tokens.append(s[i])
                i += 1
            elif s[i:i+2] == '**':
                tokens.append('**')
                i += 2
            elif s[i:i+2] == '//':
                tokens.append('//')
                i += 2
            elif s[i] in '+-*/%':
                tokens.append(s[i])
                i += 1
            elif s[i].isdigit():
                j = i
                while j < len(s) and (s[j].isdigit() or s[j] == '.'):
                    j += 1
                token = s[i:j]
                if token.endswith('.') or token.count('.') > 1:
                    raise ValueError("Invalid number")
                tokens.append(token)
                i = j
            else:
                raise ValueError("Invalid character")
        return tokens
    
    tokens = tokenize(s)
    parser = Parser(tokens)
    result = parser.parse_expr()
    if parser.pos < len(tokens):
        raise ValueError("Unexpected token")
    return result

ANSWERS = {
    "h1": 23,
    "h2": ["Gus", "Dee", "Ben", "Ana", "Fay", "Cy", "Eli"],
    "h3": ["[12, 12, 12]", "[1, 3] [2] [1, 3] True", "[0, 1, 4, 9] []", "['b', 'a', 'c'] 7", "['Fig', 'pear', 'kiwi', 'apple']", "0 2 2 0", "ec [2, 1] -4 2"],
    "h4": 187490
}
