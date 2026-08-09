import scrapy


class TaobaoProductItem(scrapy.Item):
    name = scrapy.Field()
    price = scrapy.Field()
    sales = scrapy.Field()
    shop = scrapy.Field()
    location = scrapy.Field()
    keyword = scrapy.Field()
    page = scrapy.Field()
    product_url = scrapy.Field()
    image_url = scrapy.Field()
    crawl_time = scrapy.Field()
    brand = scrapy.Field()
    category = scrapy.Field()
