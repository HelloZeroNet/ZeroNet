import logging
import re
import time
import os
import json

from Config import config
from Plugin import PluginManager

allow_reload = False  # No reload supported

log = logging.getLogger("ZeronameCachedPlugin")


@PluginManager.registerTo("SiteManager")
class SiteManagerPlugin(object):
    def load_cache(self):
        if hasattr(self, "zero_cache"):
           return

        self.cache_file_path = os.path.dirname(os.path.abspath(__file__)) + "/../../domains_cache.json"
        if not os.path.isfile(self.cache_file_path):
           zero_cache = {
              "domains": {},
              "update_interval": 180,
              "last_updated": 0,
              "update_time": 0,
              "use_cache": True
           }
           with open(self.cache_file_path, 'w') as f: 
                json.dump(zero_cache, f, indent=2, sort_keys=True)
        
        with open(self.cache_file_path, 'r') as f: 
             self.zero_cache = json.load(f)

    def update_cache(self):
        self.load_cache()
        if not self.cache_need_update():
           return

        zero_names_len = len(self.zero_names)
        for i in range(0, zero_names_len):
            self.loadZeroName(i)
            self.zero_cache["domains"].update(self.zero_names[i].db_domains)
            
        updated = time.time()
        self.zero_cache["last_updated"] = updated
        self.zero_cache["update_time"] = updated + self.zero_cache["update_interval"]   
        with open(self.cache_file_path, 'w') as f: 
             json.dump(self.zero_cache, f, indent=2, sort_keys=True)        

    def cache_need_update(self):
        self.load_cache()
        if not self.zero_cache["use_cache"]:
           return False

        last_updated = self.zero_cache["last_updated"]
        update_interval = self.zero_cache["update_interval"]
        if update_interval <= 0:
           return True
           
        if last_updated <= 0:
           return True

        last_updated = last_updated + update_interval
        if time.time() <= last_updated:
           return True
           
    def get_item_from_zero_cache(self, item):
        self.update_cache()
        if not self.zero_cache["use_cache"]:
           return None

        domains = self.zero_cache["domains"]
        return domains.get(item)
                   
           
    def __init__(self, *args, **kwargs):
        super(SiteManagerPlugin, self).__init__(*args, **kwargs)
        self.zero_names = [] 
        self.load_cache()  
        # fallback for old ZeroNet versions
        self.hasattr_isDomainCached = hasattr(super(SiteManagerPlugin, self), "isDomainCached")
        self.hasattr_resolveDomainCached = hasattr(super(SiteManagerPlugin, self), "resolveDomainCached")
       
        if not self.hasattr_isDomainCached:
           def _isDomain(domain):
               log.debug("ZeroNameCached: call isDomain")
               return self.isDomainCached(domain) #or super(SiteManagerPlugin, self).isDomain
                
           self.isDomain = _isDomain

        if not self.hasattr_resolveDomainCached:        
           def _resolveDomain(domain):
               log.debug("ZeroNameCached: call resolveDomain")
               return self.resolveDomainCached(domain) #or super(SiteManagerPlugin, self).resolveDomain
                
           self.resolveDomain = _resolveDomain

    def load(self, *args, **kwargs):
        super(SiteManagerPlugin, self).load(*args, **kwargs)
        self.load_cache()
           
        if not self.zero_names:
           self.zero_names = []
           def get_zero_name_obj():
               zero_name_obj = {
                    "site_zeroname": None,
                    "site_zeroname_modified": None,
                    "db_domains": None,
                    "db_domains_modified": None,
                    "bit_resolver": None,
                    "loaded": None
               }
               class ZeroNameObj(object):
                     def __init__(self, *args, **kwargs):
                         self.__dict__.update(zero_name_obj)
               return ZeroNameObj
               
           self.create_zno = get_zero_name_obj()     
                
        for bit_resolver in config.bit_resolvers:
            zno = self.create_zno()
            log.debug("ZeroNameCachedPlugin bit_resolver: " + bit_resolver)
            zno.bit_resolver = bit_resolver
            if not self.get(bit_resolver):
               zno.site_zeroname = self.need(bit_resolver)  # Need ZeroName site
              
            self.zero_names.append(zno)
        self.update_cache()        
        
    #Return: see resolveBitDomain from the ZeroName Plugin
    def loadZeroName(self, i):
        zno = self.zero_names[i] 
        #log.debug("ZeroNameCachedPlugin zno: " + zno)
        log.debug("ZeroNameCached: Resolve from : %s" % zno.bit_resolver)
        if (not zno.site_zeroname) or (not zno.loaded):
           zno.site_zeroname = self.need(zno.bit_resolver)
           log.debug("ZeroNameCached: Load site site_zeroname : %s" % zno.site_zeroname)

        zno.site_zeroname_modified = zno.site_zeroname.content_manager.contents.get("content.json", {}).get("modified", 0)
        log.debug("ZeroNameCached: test zno.db_domains_modified != zno.site_zeroname_modified ")
        if (not zno.db_domains) or (zno.db_domains_modified != zno.site_zeroname_modified) or (not zno.loaded):
            zno.site_zeroname.needFile("data/names.json", priority=10)
            log.debug("ZeroNameCached: needFile")
            s = time.time()
            try:
                zno.db_domains = zno.site_zeroname.storage.loadJson("data/names.json")
                zno.loaded = True
            except Exception as err:
                log.error("ZeroNameCached: Error loading names.json: %s" % err)
                zno.loaded = False

            log.debug(
                "ZeroNameCached: Domain db with %s entries loaded in %.3fs (modification: %s -> %s)" %
                (len(zno.db_domains), time.time() - s, zno.db_domains_modified, zno.site_zeroname_modified)
            )
            zno.db_domains_modified = zno.site_zeroname_modified
            
        self.zero_names[i] = zno
            
    # Return: True if the address is .bit domain
    # Use the cached funtion in order to have a entry point before the ZeroName plugin is called
    def isBitDomainCached(self, address):
        log.debug("ZeroNameCached domain to be resolved: " + address) 
        isDomainZite = bool(re.match(r"(.*?)([A-Za-z0-9_-]+\.bit)$", address))
        log.debug("ZeroNameCached: call isBitDomainCached boolean: " + str(isDomainZite))
        return isDomainZite
        
    def resolveBitDomainCached(self, domain):
        log.debug("ZeroNameCached: call resolveBitDomainCached")
        domain = domain.lower()
        log.debug("ZeroNameCachedPlugin domain: " + domain)
        item = self.get_item_from_zero_cache(domain)
        if not item == None:
           log.debug("ZeroNameCachedPlugin get cached domain: " + domain)
           return item

        zero_names_len = len(self.zero_names)
        log.debug("ZeroNameCachedPlugin zero_names_len: " + str(zero_names_len))
        for i in range(0, zero_names_len):
            self.loadZeroName(i)
            zno = self.zero_names[i]
            if not zno.loaded:
               log.debug("ZeroNameCachedPlugin domain: zno.loaded " + str(zno.loaded))
               continue
            
            if not domain in zno.db_domains.keys():
               log.debug("ZeroNameCachedPlugin domain: resolved domain::::::::::::: " + domain)
               continue
            
            return zno.db_domains.get(domain)
        
        # fallback for old ZeroNet versions
        if not self.hasattr_resolveDomainCached:
           log.debug("ZeroNameCached: call fallback resolveDomain")
           return super(SiteManagerPlugin, self).resolveDomain(domain)
        
        log.debug("ZeroNameCached: fallback to original resolveDomainCached")
        return super(SiteManagerPlugin, self).resolveDomainCached(domain)

    # Turn domain into address
    # Use the cached funtion in order to have a entry point before the ZeroName plugin is called
    def resolveDomainCached(self, domain):
        log.debug("ZeroNameCached: call resolveDomainCached")

        return self.resolveBitDomainCached(domain)

    # Return: True if the address is domain
    # Use the cached funtion in order to have a entry point before the ZeroName plugin is called
    def isDomainCached(self, domain):
        log.debug("ZeroNameCached: call isDomainCached")
        return self.isBitDomainCached(domain) or super(SiteManagerPlugin, self).isDomain(domain)

@PluginManager.registerTo("ConfigPlugin")
class ConfigPlugin(object):
    def createArguments(self):
        group = self.parser.add_argument_group("ZeronameCachedPlugin")
        group.add_argument(
            "--bit_resolvers", help="ZeroNameCached: ZeroNet sites to resolve .bit domains",
            default=["1Name2NXVi1RDPDgf5617UoW7xA6YrhM9F", "1SitesVCdgNfHojzf2aGKQrD4dteAZR1k", "1E97TpiDiCj1WGhZWxoKjBV9KkVty1PFsq"], nargs='+', metavar="0net_addresses"
        )            # zeronet resolver,                     # zeronetx resolver                # zeronet is nice resolver

        log.debug("ZeroNameCached has created the arguments for you!")
        return super(ConfigPlugin, self).createArguments()        