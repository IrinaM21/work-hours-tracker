import math

from utils import Utils

from llama_cpp import Llama

from sentence_transformers import SentenceTransformer

# downloaded from huggingface on first use (~4.4GB), cached after
LLM_REPO = "bartowski/Mistral-7B-Instruct-v0.3-GGUF"
LLM_FILE = "Mistral-7B-Instruct-v0.3-Q4_K_M.gguf"

# explains note tags, used in prompts
NOTE_TAGS = """Each note is one of:
        - <task>: a task's name and area, with its <due> date and time
        - <grade>: an assignment's class, type, and number, with its <due> date and score
        - <daily note>: a note the user wrote, with the date and time it was written"""

class Assistant(Utils):
    
    def __init__(self):
        self.model = Llama.from_pretrained(
            repo_id=LLM_REPO, 
            filename=LLM_FILE, 
            n_threads=8, 
            n_ctx=8192, 
            n_gpu_layers=40, 
            verbose=False)
        self.embed = None
        self.notes = None
        self.embedder = None
    
    def get_week_notes(self, df):
        notes = []
        for _, task in df.iterrows():
            n = task["task_name"]
            s = task["short_goal"]
            d = task["due MM/DD/YY"]
            t = task["due HH:MM"]
            notes += [task]
        return notes
    
    def make_total_note(self, n):
        t = ""
        for note in n:
            nm = note["task_name"]
            s = note["short_goal"]
            d = note["due MM/DD/YY"]
            tm = note["due HH:MM"]
            notes = note["notes"]
            t += f"<note> <task> {nm + " " + s}</task> <due>{d + " " + tm}</due> <content>{notes}</content> </note>"
        return t

    def make_grade_notes(self, grades):
        # one labeled note per grade, empty if no grades file
        if grades is None:
            return []
        n = "notes"
        return [f"<note> <grade> {g["class"]} {g["type"]} {g["name"]}</grade> <due>{g["date"]}</due> <content>score {g["score"]}: {g[n]}</content> </note>"
                for _, g in grades.iterrows()]

    def make_daily_notes(self, daily_notes):
        # daily_notes: "MM/DD/YY" -> list of (time written, note)
        return [f"<note> <daily note> {date + " " + time_written}</daily note> <content>{note}</content> </note>"
                for date, day_notes in daily_notes.items() for time_written, note in day_notes]

    def load_docs_for_retrieval(self, td, grades, daily_notes):

        if not self.notes:

            task_notes = [{col: td[col][i] for col in td} for i in range(len(td["task_name"]))] # rows of task dict
            task_notes = [self.make_total_note([note]) for note in task_notes if note["notes"]] # label with task and deadline, skip empty

            self.notes = task_notes + self.make_grade_notes(grades) + self.make_daily_notes(daily_notes)
    
    def count_term_freqs(self,doc,fs,terms,idfs):
        doc = doc.lower()
        for i in range(len(terms)):
            fs[i] += doc.count(terms[i])
            idfs[i] += fs[i] > 0 # number of docs containing term, will get inverse later
        return fs, idfs
    
    def score_bm25(self, doc, fs, terms, idfs, scores,l_avg):
        b = 0.75
        k1 = 1.2
        score = 0
        for i in range(len(fs)):
            score += idfs[i] * (fs[i]*(k1+1)) / (fs[i] + k1*(1-b+b*len(doc)/l_avg))
        return score

    def bm25(self, query,n):
        terms = query.strip().lower().split()
        fs = {}
        idfs = [0] * len(terms)
        l_avg = 0
        for doc in self.notes:
            l_avg += len(doc) # just sum for now
            # idfs only updated with number of docs containing each term
            fs[doc], idfs = self.count_term_freqs(doc,[0] * len(terms),terms,idfs)
        l_avg /= len(self.notes) # get average length of docs
        idfs = [math.log((len(self.notes) - d + 0.5) / (d + 0.5) + 1) for d in idfs] # inverse doc frequency, rarer terms weigh more
        scores = {}
        for doc in fs:
            scores[doc] = self.score_bm25(doc, fs[doc], terms, idfs, scores, l_avg)
        return sorted(scores, key=scores.get, reverse=True)[:n]
        
    def get_embeddings(self,query=False):
        # so we don't load model for every query
        if not self.embedder:
            self.embedder = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
        if query:
            return self.embedder.encode_query(query)
        return self.embedder.encode(self.notes)
    
    def cos_sim(self, doc, query):
        a = sum(x * x for x in doc) ** 0.5 # vector norms
        b = sum(x * x for x in query) ** 0.5
        prod = []
        for i in range(len(doc)):
           prod += [doc[i] * query[i]]
        return sum(prod) / (a * b)
    
    def semantic(self, query, n):
        # so we don't embed all notes on every query
        if not self.embed:
            self.embed = list(self.get_embeddings()) # list so "not" works, numpy arrays raise
        query = self.get_embeddings(query)
        scores = {}
        for i, doc in enumerate(self.embed):
            scores[i] = self.cos_sim(doc, query)
        return [self.notes[i] for i in sorted(scores, key=scores.get, reverse=True)[:n]]

    def retrieve(self, query,n=10):
        # not merging for now
        if not self.notes: # nothing to retrieve from
            return []
        refs = self.bm25(query,n) + self.semantic(query,n)
        return set(refs) # drop notes found by both
    
    def assist(self, query):
        refs = self.retrieve(query)
        params = {
        "max_tokens": 1000,
        "temperature": 0.7
        }

        prompt = f"""
        You are a helpful assistant. Answer the user's query using the given relevant notes.
        {NOTE_TAGS}
        <notes>{"\n".join(refs)}</notes>
        <query>{query}</query>
        Your response should ONLY include your answer. Do NOT output the relevant notes.
        """

        output = self.model(
            prompt,
            **params,
        )

        return output["choices"][0]["text"].strip()
    
    def summarize_notes(self, total_note):
        

        params = {
        "max_tokens": 1000,
        "temperature": 0.7
        }

        prompt = f"""
        You are a productivity analyst. Summarize the following notes from the past week.
        {NOTE_TAGS}
        <notes>{total_note}</notes>
        Your response should ONLY include your summary. Do NOT output the notes themselves.
        """

        output = self.model(
            prompt,
            **params,
        )

        return output["choices"][0]["text"].strip()
    
    def summary(self, df, grades, daily_notes):
        # df: week's done tasks, grades: week's grades, daily_notes: week's daily notes
        n = self.get_week_notes(df)
        total_note = self.make_total_note(n) + "".join(self.make_grade_notes(grades)) + "".join(self.make_daily_notes(daily_notes))
        note_sum = self.summarize_notes(total_note)
        return note_sum