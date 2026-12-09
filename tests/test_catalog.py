import unittest
from engine import allowed, clean_url, catalog_entries, slug

class CatalogTests(unittest.TestCase):
    def test_reject_external_and_unsafe_links(self):
        for url in ('javascript:alert(1)','https://evil.test/a','mailto:me@example.org','#fragment','data:text/html,a'):
            self.assertIsNone(clean_url(url,'https://www.estudesemfronteiras.com/curso'))
    def test_relative_links_and_fragment(self):
        self.assertEqual(clean_url('/course/aula?id=4#passo','https://www.estudesemfronteiras.com/grade'),
            'https://www.estudesemfronteiras.com/course/aula?id=4')
    def test_catalog_deduplicates_and_filters(self):
        entries=catalog_entries([
            {'text':'Engenharia de Requisitos I','href':'/curso/123'},
            {'text':'Engenharia de Requisitos I','href':'/curso/123'},
            {'text':'Enviar resposta','href':'/curso/enviar'},
            {'text':'Link externo','href':'https://external.test'},
            {'text':'Conteúdo do Livro','href':'/aula/456'}], 'https://www.estudesemfronteiras.com/index.php')
        self.assertEqual(len(entries),2)
        self.assertEqual(entries[1]['title'],'Conteúdo do Livro')
    def test_allowed_hosts(self):
        self.assertTrue(allowed('https://www.estudesemfronteiras.com/aulas'))
        self.assertFalse(allowed('https://estudesemfronteiras.com.evil.com/'))
    def test_slug(self):
        self.assertEqual(slug('Engenharia de Requisitos II'),'engenharia-de-requisitos-ii')
if __name__=='__main__': unittest.main()